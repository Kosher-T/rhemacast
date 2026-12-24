"""PERF0: run a command under a CPU-time quota scoped to that command only.

Default path (quota): the command runs in a user systemd scope with a
``cpu.max`` quota and an ``AllowedCPUs`` pin, so it gets slower as if the
CPU were slower, while every other process on the machine keeps full
speed. If the scope cannot be created the tool fails loudly; it never
falls back to an unthrottled run.

Global path (opt-in only): actually cap the machine-wide cpufreq maximum.
It refuses to run unless approval is passed explicitly, prints a warning
that the whole machine is throttled, records the prior state, and restores
it in a ``finally`` block and on SIGINT/SIGTERM. See
``docs/PERF0_throttle_tool.md`` for the calibration and the usage rules.

The module is importable: polish measurements can call ``run_quota`` and
``append_perf_row`` directly instead of shelling out.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

#: Measured sustained single-core frequency of the calibration machine
#: (2026-12-24: ``scaling_cur_freq`` under a pinned busy loop read about
#: 2.0 GHz; ``cpuinfo_max_freq`` nameplates 2.4 GHz). A 1 GHz target on
#: this calibration is a 50 percent quota of one core.
MEASURED_SINGLE_CORE_GHZ = 2.0

DEFAULT_TARGET_GHZ = 1.0

#: Deterministic built-in workload: this many chained SHA-256 digests.
BENCHMARK_ITERATIONS = 1_000_000

PERIOD_US = 100_000

_REPO_ROOT = Path(__file__).resolve().parents[1]
PERF_LOG_PATH = _REPO_ROOT / "docs" / "PERF_LOG.md"
_SECTION = "## PERF0 throttled runs"
_TABLE_HEADER = (
    "| Date | Scenario | Mode | Target | Realized | Cores | "
    "Wall time | Peak memory | Top costs |"
)
_TABLE_SEP = "|---|---|---|---|---|---|---|---|---|"


class ThrottleUnavailable(RuntimeError):
    """The requested throttle could not be applied. Never run unthrottled."""


class GlobalThrottleNotApproved(PermissionError):
    """The machine-wide path needs explicit per-run approval. Default off."""


# ─── quota math ────────────────────────────────────────────────────────────

def quota_fraction(target_ghz: float, base_ghz: float, core_count: int) -> float:
    """Cores worth of CPU time: ``core_count * target / base``.

    One core at 1 GHz on the 2.0 GHz calibration is 0.5 (``cpu.max``
    50000/100000). An explicitly multi-core task on N cores scales to
    ``N * target / base`` so each core is equally slowed.
    """
    if base_ghz <= 0 or target_ghz <= 0 or core_count < 1:
        raise ValueError("target_ghz, base_ghz and core_count must be positive")
    return core_count * (target_ghz / base_ghz)


def cpu_max_string(fraction: float) -> str:
    """The ``cpu.max`` value for a quota fraction: ``"<quota> 100000"``."""
    quota_us = max(1000, int(round(fraction * PERIOD_US)))
    return f"{quota_us} {PERIOD_US}"


def _pct_text(fraction: float) -> str:
    pct = fraction * 100.0
    text = f"{pct:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def benchmark(iterations: int = BENCHMARK_ITERATIONS) -> str:
    """Deterministic CPU-bound workload: a chained SHA-256 loop.

    Same seed in, same digest out, on any machine. The digest is the
    proof the same work ran; the wall time is the measurement.
    """
    import hashlib

    digest = b"perf0-throttled-perf-benchmark"
    for _ in range(iterations):
        digest = hashlib.sha256(digest).digest()
    return digest.hex()


# ─── results and the perf log ──────────────────────────────────────────────

@dataclass
class PerfResult:
    scenario: str
    mode: str  # "quota", "global" or "none" (explicit unthrottled baseline)
    target_ghz: float | None
    realized: str
    cores: str
    wall_s: float
    exit_code: int
    peak_memory_mb: float | None = None
    top_costs: tuple[str, ...] = ()
    date: str = ""

    def summary(self) -> str:
        target = "n/a" if self.target_ghz is None else f"{self.target_ghz:g} GHz"
        peak = "n/a" if self.peak_memory_mb is None else f"{self.peak_memory_mb:.1f} MB"
        return (
            f"PERF0 scenario={self.scenario!r} mode={self.mode} "
            f"target={target} realized={self.realized} cores={self.cores} "
            f"wall={self.wall_s:.3f}s exit={self.exit_code} peak_child_rss={peak}"
        )

    def log_row(self) -> str:
        def cell(text: object) -> str:
            return str(text).replace("|", "/").strip()

        target = "n/a" if self.target_ghz is None else f"{self.target_ghz:g} GHz"
        peak = "n/a" if self.peak_memory_mb is None else f"{self.peak_memory_mb:.1f} MB"
        costs = "; ".join(self.top_costs) if self.top_costs else "n/a"
        return (
            f"| {cell(self.date or 'n/a')} | {cell(self.scenario)} | "
            f"{cell(self.mode)} | {cell(target)} | {cell(self.realized)} | "
            f"{cell(self.cores)} | {self.wall_s:.3f} s | {cell(peak)} | "
            f"{cell(costs)} |"
        )


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def append_perf_row(path: Path, result: PerfResult) -> Path:
    """Append one PERF0 row to the perf log, creating its table if absent.

    The table lives under its own ``## PERF0 throttled runs`` heading so
    rows from this tool never land inside another task's table. Read it
    this way: lower wall time at the same realized quota is faster;
    comparing runs at different quotas is meaningless.
    """
    if not result.date:
        result.date = _today()
    row = result.log_row()
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "# Performance log\n\n"
            f"{_SECTION}\n\n"
            "One row per throttled run from `tools/throttled_perf.py`.\n\n"
            f"{_TABLE_HEADER}\n{_TABLE_SEP}\n{row}\n",
            encoding="utf-8",
        )
        return path
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == _SECTION), None)
    if start is None:
        lines += ["", _SECTION, "",
                  "One row per throttled run from `tools/throttled_perf.py`.",
                  "", _TABLE_HEADER, _TABLE_SEP, row]
    else:
        insert_at = len(lines)
        for i in range(start + 1, len(lines)):
            if lines[i].startswith("## "):
                insert_at = i
                break
            if lines[i].startswith("|") and "Date" not in lines[i] \
                    and set(lines[i]) <= set("|- "):
                continue
            if lines[i].startswith("|"):
                insert_at = i + 1
        lines.insert(insert_at, row)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ─── quota path (default) ──────────────────────────────────────────────────

def _peak_child_mb() -> float | None:
    try:
        import resource

        kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    except Exception:
        return None
    # Linux reports ru_maxrss in KiB.
    return kb / 1024.0 if kb else None


def _scope_cgroup_path(unit: str) -> Path | None:
    try:
        out = subprocess.run(
            ["systemctl", "--user", "show", unit, "-p", "ControlGroup",
             "--value"],
            capture_output=True, text=True, timeout=10)
    except Exception:
        return None
    rel = out.stdout.strip()
    if out.returncode != 0 or not rel:
        # Fallback scan: scopes for this user sit under one app.slice.
        for candidate in Path("/sys/fs/cgroup/user.slice").rglob(unit):
            if candidate.is_dir():
                return candidate
        return None
    path = Path("/sys/fs/cgroup") / rel.lstrip("/")
    return path if path.is_dir() else None


def _require_systemd_scope() -> None:
    """Fail loudly before running anything if a scope cannot be created."""
    if shutil.which("systemd-run") is None:
        raise ThrottleUnavailable(
            "systemd-run not found; refusing to run the command unthrottled. "
            "Install/boot a user systemd manager or run without PERF0.")
    controllers = Path("/sys/fs/cgroup/cgroup.controllers")
    try:
        text = controllers.read_text(encoding="utf-8")
    except OSError as exc:
        raise ThrottleUnavailable(
            f"cgroup v2 controllers unreadable ({exc}); refusing to run "
            "unthrottled.") from exc
    if "cpu" not in text.split():
        raise ThrottleUnavailable(
            "cgroup v2 has no cpu controller here; refusing to run "
            "unthrottled.")
    probe_unit = f"rhemacast-perf-probe-{os.getpid()}.scope"
    probe = subprocess.run(
        ["systemd-run", "--user", "--scope", "--quiet", "--collect",
         f"--unit={probe_unit}", "--property=CPUQuota=100%", "--", "true"],
        capture_output=True, text=True, timeout=30)
    if probe.returncode != 0:
        raise ThrottleUnavailable(
            "could not create a user systemd scope "
            f"(exit {probe.returncode}: {(probe.stderr or probe.stdout).strip()}); "
            "refusing to run unthrottled.")


def _stop_unit(unit: str) -> None:
    try:
        subprocess.run(["systemctl", "--user", "stop", unit],
                       capture_output=True, text=True, timeout=15)
    except Exception:
        pass


def run_quota(command: list[str], *, target_ghz: float = DEFAULT_TARGET_GHZ,
              base_ghz: float = MEASURED_SINGLE_CORE_GHZ,
              cores: tuple[str, ...] = ("0",), scenario: str = "",
              top_costs: tuple[str, ...] = ()) -> PerfResult:
    """Run ``command`` in a CPU-quota scope pinned to ``cores``.

    Raises :class:`ThrottleUnavailable` (running nothing) if the scope
    cannot be created. On SIGINT/SIGTERM the scope unit is stopped, which
    kills the command tree inside it; on SIGKILL no code can run, so the
    scope lives exactly as long as the command it contains and systemd
    collects it when the command ends.
    """
    _require_systemd_scope()
    fraction = quota_fraction(target_ghz, base_ghz, len(cores))
    unit = f"rhemacast-perf-{os.getpid()}.scope"
    full = [
        "systemd-run", "--user", "--scope", "--quiet", "--collect",
        f"--unit={unit}",
        f"--property=CPUQuota={_pct_text(fraction)}%",
        f"--property=AllowedCPUs={','.join(cores)}",
        "--", *command,
    ]
    observed: dict[str, str] = {}
    stop_poll = threading.Event()

    def poll() -> None:
        cgroup = None
        while not stop_poll.is_set():
            if cgroup is None:
                cgroup = _scope_cgroup_path(unit)
            if cgroup is not None:
                try:
                    observed["cpu.max"] = (cgroup / "cpu.max").read_text(
                        encoding="utf-8").strip()
                except OSError:
                    cgroup = None
                try:
                    observed["cpuset.cpus"] = (cgroup / "cpuset.cpus").read_text(
                        encoding="utf-8").strip()
                except Exception:
                    pass
                if "cpu.max" in observed:
                    return
            stop_poll.wait(0.025)

    proc: subprocess.Popen | None = None
    interrupted = {"signal": None}

    def handler(signum, _frame):
        # Only flag and terminate here; the finally block stops the scope
        # unit, which is what kills any orphaned grandchildren inside it.
        interrupted["signal"] = signum
        if proc is not None and proc.poll() is None:
            proc.terminate()

    previous: dict[int, object] = {}
    started = time.perf_counter()
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                previous[sig] = signal.signal(sig, handler)
            except (ValueError, OSError):
                pass
        proc = subprocess.Popen(full)
        thread = threading.Thread(target=poll, daemon=True)
        thread.start()
        exit_code = proc.wait()
        wall_s = time.perf_counter() - started
        stop_poll.set()
        thread.join(timeout=2)
    finally:
        stop_poll.set()
        for sig, old in previous.items():
            try:
                signal.signal(sig, old)  # type: ignore[arg-type]
            except Exception:
                pass
        # A scope whose client went away can outlive its command (orphaned
        # grandchildren stay inside it). Stopping the unit is the cleanup
        # the finally block guarantees on every path code can reach.
        _stop_unit(unit)
    if interrupted["signal"] is not None:
        exit_code = 128 + int(interrupted["signal"])
    if "cpu.max" in observed:
        realized_cores = observed.get("cpuset.cpus", ",".join(cores))
        realized = (f"cpu.max {observed['cpu.max']} "
                    f"({_pct_text(fraction)}% of {len(cores)} core(s))")
        cores_text = realized_cores
    else:
        realized = (f"CPUQuota={_pct_text(fraction)}% requested "
                    "(scope ended before first poll)")
        cores_text = ",".join(cores)
    return PerfResult(
        scenario=scenario or " ".join(command[:2]),
        mode="quota",
        target_ghz=target_ghz,
        realized=realized,
        cores=cores_text,
        wall_s=wall_s,
        exit_code=int(exit_code),
        peak_memory_mb=_peak_child_mb(),
        top_costs=tuple(top_costs),
        date=_today(),
    )


def run_unthrottled(command: list[str], *, cores: tuple[str, ...] = ("0",),
                    scenario: str = "",
                    top_costs: tuple[str, ...] = ()) -> PerfResult:
    """Explicit unthrottled baseline (pinned, so the compare is fair)."""
    full = list(command)
    if cores and shutil.which("taskset"):
        full = ["taskset", "-c", ",".join(cores), *full]
    print("PERF0 WARNING: running UNTHROTTLED (explicit baseline only); "
          "this number must never be reported as throttled.")
    started = time.perf_counter()
    exit_code = subprocess.run(full).returncode
    return PerfResult(
        scenario=scenario or " ".join(command[:2]),
        mode="none",
        target_ghz=None,
        realized="none (unthrottled baseline)",
        cores=",".join(cores),
        wall_s=time.perf_counter() - started,
        exit_code=int(exit_code),
        peak_memory_mb=_peak_child_mb(),
        top_costs=tuple(top_costs),
        date=_today(),
    )


# ─── global path (opt-in only, machine-wide) ───────────────────────────────

class _GlobalState:
    """Recorded cpufreq state for every policy, with restore.

    ``scaling_max_freq`` is capped to the target as the fixed-frequency
    mechanism; the governor of each policy is recorded and restored too,
    so nothing about the prior state is lost.
    """

    def __init__(self, root: Path | None = None, writer=None):
        self.root = Path(root or "/sys/devices/system/cpu/cpufreq")
        self._writer = writer or self._write_file
        self.policies: list[Path] = sorted(
            p for p in self.root.glob("policy*") if p.is_dir())
        if not self.policies:
            # Sysfs may expose per-cpu dirs instead of policy dirs.
            cpu_root = self.root.parent
            self.policies = sorted(
                p for p in cpu_root.glob("cpu[0-9]*/cpufreq") if p.is_dir())
        self.saved: list[tuple[Path, str, str]] = []  # (dir, governor, max_khz)
        self._restored = False

    @staticmethod
    def _write_file(path: Path, value: str) -> None:
        try:
            path.write_text(value + "\n", encoding="utf-8")
            return
        except PermissionError:
            pass
        if os.geteuid() == 0:
            raise
        proc = subprocess.run(["sudo", "-n", "tee", str(path)],
                              input=value + "\n", capture_output=True,
                              text=True, timeout=30)
        if proc.returncode != 0:
            raise ThrottleUnavailable(
                f"cannot write {path} (needs root; sudo -n failed: "
                f"{proc.stderr.strip()}); global throttle not applied.")

    def record(self) -> list[tuple[Path, str, str]]:
        self.saved = []
        for policy in self.policies:
            governor = (policy / "scaling_governor").read_text(
                encoding="utf-8").strip()
            max_khz = (policy / "scaling_max_freq").read_text(
                encoding="utf-8").strip()
            self.saved.append((policy, governor, max_khz))
        return self.saved

    def apply(self, target_ghz: float) -> None:
        khz = str(int(round(target_ghz * 1_000_000)))
        for policy, _governor, _max in self.saved:
            self._writer(policy / "scaling_max_freq", khz)

    def restore(self) -> None:
        if self._restored:
            return
        self._restored = True
        failures = []
        for policy, governor, max_khz in self.saved:
            for name, value in (("scaling_max_freq", max_khz),
                                ("scaling_governor", governor)):
                try:
                    self._writer(policy / name, value)
                except Exception as exc:  # keep restoring the rest
                    failures.append(f"{policy}/{name}: {exc}")
        if failures:
            print("PERF0 WARNING: global throttle restore FAILED for "
                  + "; ".join(failures), file=sys.stderr)


def run_global(command: list[str], *, target_ghz: float = DEFAULT_TARGET_GHZ,
               approved: bool = False, scenario: str = "",
               top_costs: tuple[str, ...] = (),
               sysfs_root: Path | None = None) -> PerfResult:
    """Run ``command`` with the whole machine capped near ``target_ghz``.

    Refuses unless ``approved`` is explicitly true, which in this project
    means Kosher stated approval for this specific run himself. Prints a
    visible warning, records state first, and restores it in ``finally``
    and on signal, even when the command crashes.
    """
    if not approved:
        raise GlobalThrottleNotApproved(
            "global (machine-wide) throttle refused: pass approved=True "
            "only when Kosher approved a global throttle for this run. "
            "The quota path (run_quota) is the default.")
    state = _GlobalState(root=sysfs_root)
    if not state.policies:
        raise ThrottleUnavailable(
            f"no cpufreq policies under {state.root}; global throttle "
            "not applied.")
    print("PERF0 WARNING: THE WHOLE MACHINE IS THROTTLED to a "
          f"{target_ghz:g} GHz cap for the duration of this run. "
          "Other work will be slower. Ctrl+C restores it.")
    saved = state.record()
    governors = sorted({governor for _p, governor, _m in saved})

    def handler(signum, _frame):
        state.restore()
        raise KeyboardInterrupt(f"signal {signum}")

    previous: dict[int, object] = {}
    started = time.perf_counter()
    exit_code = 1
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                previous[sig] = signal.signal(sig, handler)
            except (ValueError, OSError):
                pass
        state.apply(target_ghz)
        exit_code = subprocess.run(list(command)).returncode
    except KeyboardInterrupt:
        exit_code = 130
    finally:
        state.restore()
        for sig, old in previous.items():
            try:
                signal.signal(sig, old)  # type: ignore[arg-type]
            except Exception:
                pass
    khz = int(round(target_ghz * 1_000_000))
    return PerfResult(
        scenario=scenario or " ".join(command[:2]),
        mode="global",
        target_ghz=target_ghz,
        realized=f"scaling_max_freq={khz} kHz on {len(saved)} policy(ies); "
                 f"governors were {','.join(governors) or 'unknown'}",
        cores="all (machine-wide)",
        wall_s=time.perf_counter() - started,
        exit_code=int(exit_code),
        peak_memory_mb=_peak_child_mb(),
        top_costs=tuple(top_costs),
        date=_today(),
    )


# ─── CLI ───────────────────────────────────────────────────────────────────

def _benchmark_child(argv: list[str]) -> int:
    iterations = int(argv[1]) if len(argv) > 1 else BENCHMARK_ITERATIONS
    print(benchmark(iterations))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--benchmark-child"]:
        return _benchmark_child(argv)
    if "--" in argv:
        split = argv.index("--")
        head, command = argv[:split], argv[split + 1:]
    else:
        head, command = argv, []

    parser = argparse.ArgumentParser(
        description="Run a command under a process-scoped CPU quota "
                    "(default) or, only with explicit approval, a "
                    "machine-wide cpufreq cap.")
    parser.add_argument("--target-ghz", type=float, default=DEFAULT_TARGET_GHZ)
    parser.add_argument("--base-ghz", type=float,
                        default=MEASURED_SINGLE_CORE_GHZ)
    parser.add_argument("--cores", type=int, default=1,
                        help="pinned core count at target_ghz each (default 1)")
    parser.add_argument("--core-list", default="",
                        help="explicit pinned cores, e.g. 0,2 (overrides --cores)")
    parser.add_argument("--no-throttle", action="store_true",
                        help="explicit unthrottled baseline (proof runs only)")
    parser.add_argument("--global", action="store_true", dest="global_",
                        help="machine-wide cpufreq cap; needs --approve-global")
    parser.add_argument("--approve-global", action="store_true",
                        help="Kosher approved a global throttle for THIS run")
    parser.add_argument("--benchmark", action="store_true",
                        help="run the built-in benchmark as the command")
    parser.add_argument("--log-scenario", default="",
                        help="append a PERF_LOG row under this scenario name")
    parser.add_argument("--log-path", default=str(PERF_LOG_PATH))
    parser.add_argument("--top-costs", default="",
                        help="semicolon-separated top costs for the log row")
    args = parser.parse_args(head)

    if args.core_list:
        cores = tuple(part.strip() for part in args.core_list.split(",")
                      if part.strip())
    else:
        cores = tuple(str(i) for i in range(max(1, args.cores)))
    if args.benchmark:
        command = [sys.executable, str(Path(__file__).resolve()),
                   "--benchmark-child", str(BENCHMARK_ITERATIONS)]
    if not command:
        parser.error("no command after -- (or use --benchmark)")
    top_costs = tuple(part.strip() for part in args.top_costs.split(";")
                      if part.strip())
    scenario = args.log_scenario or " ".join(command[:3])

    if args.global_ and not args.no_throttle:
        print(f"PERF0 global throttle requested: target={args.target_ghz:g} GHz, "
              f"approved={args.approve_global}", flush=True)
        try:
            result = run_global(command, target_ghz=args.target_ghz,
                                approved=args.approve_global, scenario=scenario,
                                top_costs=top_costs)
        except GlobalThrottleNotApproved as exc:
            print(f"PERF0 REFUSED: {exc}", file=sys.stderr)
            return 3
        except ThrottleUnavailable as exc:
            print(f"PERF0 UNAVAILABLE: {exc}", file=sys.stderr)
            return 2
    elif args.no_throttle:
        result = run_unthrottled(command, cores=cores, scenario=scenario,
                                 top_costs=top_costs)
    else:
        fraction = quota_fraction(args.target_ghz, args.base_ghz, len(cores))
        print(f"PERF0 quota planned: target={args.target_ghz:g} GHz "
              f"base={args.base_ghz:g} GHz cores={','.join(cores)} "
              f"quota={_pct_text(fraction)}% ({cpu_max_string(fraction)})",
              flush=True)
        try:
            result = run_quota(command, target_ghz=args.target_ghz,
                               base_ghz=args.base_ghz, cores=cores,
                               scenario=scenario, top_costs=top_costs)
        except ThrottleUnavailable as exc:
            print(f"PERF0 UNAVAILABLE: {exc}", file=sys.stderr)
            return 2
    print(result.summary())
    if args.log_scenario:
        append_perf_row(Path(args.log_path), result)
        print(f"PERF0 log row appended to {args.log_path}")
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
