"""Process-tree observer for the WebEngine suites (S11 item 1).

Measures, for one process tree: Python RSS, ``QtWebEngineProcess`` children
and Chrome/Chromium children, with counts and total RSS. Two entry points:

* the autouse conftest fixture, enabled by ``RHEMACAST_PROC_WATCH=1``, which
  records the tree before and after every test;
* this file as a CLI, which runs pytest one file at a time in a child process,
  samples the child's whole tree for peak RSS, and aggregates the fixture
  records into: file | tests | peak RSS | children left | worst test.

psutil is used when installed; otherwise the same numbers come from /proc.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

QT_NAMES = ("QtWebEngineProcess",)
CHROME_NAMES = ("chrome", "google-chrome", "google-chrome-stable",
                "chromium", "chromium-browser", "headless_shell")

try:                                  # psutil is in the project venv
    import psutil
except ImportError:                   # pragma: no cover - /proc fallback
    psutil = None

ROOT = Path(__file__).resolve().parents[1]
MB = 1024.0 * 1024.0


@dataclass
class Snapshot:
    python_rss_mb: float = 0.0
    qt_count: int = 0
    qt_rss_mb: float = 0.0
    chrome_count: int = 0
    chrome_rss_mb: float = 0.0
    chrome_browsers: int = 0
    qt_renderers: int = 0

    @property
    def child_count(self) -> int:
        """Renderers and Chrome browsers, not Chrome's helper processes."""
        return self.qt_renderers + self.chrome_browsers

    @property
    def child_rss_mb(self) -> float:
        return self.qt_rss_mb + self.chrome_rss_mb

    @property
    def total_rss_mb(self) -> float:
        return self.python_rss_mb + self.child_rss_mb

    def as_dict(self) -> dict:
        data = asdict(self)
        data["child_count"] = self.child_count
        data["total_rss_mb"] = round(self.total_rss_mb, 1)
        return data


def _proc_stat(pid: int) -> tuple[int, int, str]:
    """(ppid, rss_kb, comm) from /proc; raises OSError when gone."""
    with open(f"/proc/{pid}/stat", "rb") as handle:
        raw = handle.read().decode("utf-8", "replace")
    # comm may contain spaces and parentheses; split on the last ")"
    head, tail = raw.rsplit(")", 1)
    comm = head.split("(", 1)[1]
    fields = tail.split()
    ppid = int(fields[1])
    rss_pages = int(fields[21])
    return ppid, rss_pages * (os.sysconf("SC_PAGE_SIZE") // 1024), comm


def _cmdline(pid: int) -> str:
    if psutil is not None:
        try:
            return " ".join(psutil.Process(pid).cmdline())
        except psutil.Error:
            return ""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as handle:
            return handle.read().replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        return ""


def _descendants(root_pid: int) -> list[tuple[int, int, str]]:
    """(pid, rss_kb, comm) for every descendant of root_pid."""
    if psutil is not None:
        try:
            parent = psutil.Process(root_pid)
        except psutil.Error:
            return []
        found = []
        for child in parent.children(recursive=True):
            try:
                found.append((child.pid, child.memory_info().rss // 1024,
                              child.name()))
            except psutil.Error:
                continue
        return found
    rows = []
    try:
        pids = [int(name) for name in os.listdir("/proc") if name.isdigit()]
    except OSError:
        return rows
    by_ppid: dict[int, list[int]] = {}
    stats: dict[int, tuple[int, int, str]] = {}
    for pid in pids:
        try:
            ppid, rss, comm = _proc_stat(pid)
        except (OSError, ValueError):
            continue
        stats[pid] = (ppid, rss, comm)
        by_ppid.setdefault(ppid, []).append(pid)
    stack = list(by_ppid.get(root_pid, []))
    while stack:
        pid = stack.pop()
        if pid not in stats:
            continue
        ppid, rss, comm = stats[pid]
        rows.append((pid, rss, comm))
        stack.extend(by_ppid.get(pid, []))
    return rows


def _rss_kb(pid: int) -> int:
    if psutil is not None:
        try:
            return psutil.Process(pid).memory_info().rss // 1024
        except psutil.Error:
            return 0
    try:
        return _proc_stat(pid)[1]
    except (OSError, ValueError):
        return 0


def snapshot(root_pid: int | None = None) -> Snapshot:
    root = os.getpid() if root_pid is None else root_pid
    snap = Snapshot()
    snap.python_rss_mb = _rss_kb(root) / 1024.0
    for pid, rss_kb, comm in _descendants(root):
        if comm in QT_NAMES:
            snap.qt_count += 1
            snap.qt_rss_mb += rss_kb / 1024.0
            if "--type=renderer" in _cmdline(pid):
                snap.qt_renderers += 1
        elif comm in CHROME_NAMES:
            snap.chrome_count += 1
            snap.chrome_rss_mb += rss_kb / 1024.0
            if "--type=" not in _cmdline(pid):
                snap.chrome_browsers += 1
    return snap


def system_children() -> tuple[int, int]:
    """(QtWebEngineProcess, chrome) counts for the whole machine."""
    qt = chrome = 0
    try:
        pids = [int(name) for name in os.listdir("/proc") if name.isdigit()]
    except OSError:
        return (0, 0)
    for pid in pids:
        try:
            _ppid, _rss, comm = _proc_stat(pid)
        except (OSError, ValueError):
            continue
        if comm in QT_NAMES:
            qt += 1
        elif comm in CHROME_NAMES:
            chrome += 1
    return (qt, chrome)


def format_line(snap: Snapshot) -> str:
    return (f"py {snap.python_rss_mb:.0f} MB "
            f"Qt {snap.qt_count}x {snap.qt_rss_mb:.0f} MB "
            f"chrome {snap.chrome_count}x {snap.chrome_rss_mb:.0f} MB "
            f"total {snap.total_rss_mb:.0f} MB")


# ── fixture side ────────────────────────────────────────────────────────────

def record_path() -> Path:
    return Path(os.environ.get("RHEMACAST_PROC_WATCH_OUT",
                               "/tmp/rhemacast_proc_watch.jsonl"))


def write_record(test: str, before: Snapshot, after: Snapshot) -> str:
    """Append one test's record; return the human line for the reporter."""
    delta_mb = after.total_rss_mb - before.total_rss_mb
    delta_children = after.child_count - before.child_count
    row = {"test": test, "before": before.as_dict(),
           "after": after.as_dict(), "delta_mb": round(delta_mb, 1),
           "delta_children": delta_children}
    path = record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")
    if delta_children > 0:
        return (f"LEAK children {test}: +{delta_children} "
                f"({before.child_count} -> {after.child_count})")
    if delta_mb > 150.0:
        return f"LEAK memory {test}: +{delta_mb:.0f} MB"
    return ""


# ── CLI ─────────────────────────────────────────────────────────────────────

TEST_FILES: list[str] = []


def _run_one(python: str, rel: str, records: Path,
             timeout: int = 1800) -> dict:
    if records.exists():
        records.unlink()
    env = dict(os.environ)
    env["RHEMACAST_PROC_WATCH"] = "1"
    env["RHEMACAST_PROC_WATCH_OUT"] = str(records)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    peak = 0.0
    peak_python = 0.0
    peak_children = 0
    started = time.perf_counter()
    log = Path(tempfile.mkstemp(prefix="proc-watch-", suffix=".log")[1])
    with log.open("w", encoding="utf-8") as handle:
        proc = subprocess.Popen(
            [python, "-m", "pytest", rel, "-q", "-p", "no:cacheprovider"],
            cwd=str(ROOT), env=env, stdout=handle,
            stderr=subprocess.STDOUT, start_new_session=True)

        def sample() -> None:
            nonlocal peak, peak_python, peak_children
            while proc.poll() is None:
                snap = snapshot(proc.pid)
                peak = max(peak, snap.total_rss_mb)
                peak_python = max(peak_python, snap.python_rss_mb)
                peak_children = max(peak_children, snap.child_count)
                time.sleep(0.1)

        sampler = threading.Thread(target=sample, daemon=True)
        sampler.start()
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, 9)
            proc.wait()
        sampler.join(timeout=2)
    elapsed = time.perf_counter() - started
    text = log.read_text(encoding="utf-8", errors="replace")
    log.unlink(missing_ok=True)
    summary = ""
    for line in reversed(text.splitlines()):
        if ("passed" in line or "failed" in line or "error" in line) and \
                ("=" in line or "s" in line):
            summary = line.strip("= ")
            break
    rows = []
    if records.exists():
        for line in records.read_text().splitlines():
            if line.strip():
                rows.append(json.loads(line))
    worst = max(rows, key=lambda row: row["delta_mb"]) if rows else None
    left = [row for row in rows if row["delta_children"] > 0]
    return {"file": rel, "summary": summary, "peak_mb": peak,
            "peak_python_mb": peak_python,
            "peak_children": peak_children, "seconds": elapsed,
            "tests": len(rows),
            "worst": worst, "leaks": len(left),
            "exit": proc.returncode, "tail": text.splitlines()[-25:]}


def _table(results: list[dict]) -> None:
    print("\nfile | tests | peak RSS | peak python | peak children | "
          "children left after file | worst single test")
    print("---|---|---|---|---|---|---")
    for row in results:
        worst = row["worst"]
        worst_text = ("-" if not worst else
                      f"{worst['test']} +{worst['delta_mb']:.0f} MB")
        print(f"{row['file']} | {row['tests']} | {row['peak_mb']:.0f} MB | "
              f"{row['peak_python_mb']:.0f} MB | {row['peak_children']} | "
              f"{row['leaks']} | {worst_text}")


def main(argv: list[str]) -> int:
    python = str(ROOT / "venv" / "bin" / "python")
    if not Path(python).exists():
        python = sys.executable
    files = argv[1:]
    if not files:
        print("usage: proc_watch.py tests/test_a.py [tests/test_b.py ...]")
        return 2
    records = Path(tempfile.mkdtemp(prefix="proc-watch-rec-")) / "rec.jsonl"
    before_system = system_children()
    before_tmp = set(os.listdir("/tmp"))
    results = []
    for rel in files:
        print(f"RUN {rel}", flush=True)
        result = _run_one(python, rel, records)
        results.append(result)
        print(f"  {result['summary']}  peak {result['peak_mb']:.0f} MB  "
              f"children peak {result['peak_children']}  "
              f"{result['seconds']:.0f}s", flush=True)
        if result["exit"] != 0:
            for line in result["tail"]:
                print("  | " + line)
    after_system = system_children()
    after_tmp = set(os.listdir("/tmp"))
    _table(results)
    left = (after_system[0] - before_system[0],
            after_system[1] - before_system[1])
    print(f"\nsystem children left: QtWebEngineProcess {left[0]}, "
          f"chrome {left[1]}")
    chrome_prefixes = ("rc-chrome-", "rc-highlight-", "rc-anim-runtime-",
                       "rc-render-", "s4a1-", "s4a2-", "s6b-", "s6c-",
                       "s10-group-", "s10-outline-")
    new_dirs = sorted(name for name in (after_tmp - before_tmp)
                      if name.startswith(chrome_prefixes))
    print(f"temp chrome profile dirs left: {new_dirs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
