"""PERF0: the quota throttle is process-scoped and fails loudly.

Unit tests for the quota math, the perf-log row shape and the global
path's refusal/restore logic, plus real forced-kill tests against
``systemd-run --user --scope``: SIGTERM cleans the scope up at once, and
SIGKILL leaves the scope exactly as long as its own command, after which
systemd collects it.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import throttled_perf as tp  # noqa: E402

HAVE_SYSTEMD_RUN = shutil.which("systemd-run") is not None
needs_scope = pytest.mark.skipif(not HAVE_SYSTEMD_RUN,
                                 reason="no systemd-run on this machine")


# ─── quota math ────────────────────────────────────────────────────────────

def test_quota_math_scales_with_target_base_and_cores():
    assert tp.quota_fraction(1.0, 2.0, 1) == 0.5
    assert tp.quota_fraction(1.0, 2.0, 2) == 1.0
    assert tp.quota_fraction(2.0, 2.0, 1) == 1.0
    assert tp.cpu_max_string(0.5) == "50000 100000"
    assert tp.cpu_max_string(1.0) == "100000 100000"
    assert tp.cpu_max_string(0.25) == "25000 100000"
    with pytest.raises(ValueError):
        tp.quota_fraction(0, 2.0, 1)


def test_the_benchmark_is_deterministic():
    first = tp.benchmark(5000)
    assert first == tp.benchmark(5000)
    assert len(first) == 64


# ─── perf log shape ────────────────────────────────────────────────────────

def _result(**overrides) -> tp.PerfResult:
    fields = dict(
        scenario="probe scenario", mode="quota", target_ghz=1.0,
        realized="cpu.max 50000 100000 (50% of 1 core(s))", cores="0",
        wall_s=1.234, exit_code=0, peak_memory_mb=12.5,
        top_costs=("hashlib loop",), date="2026-12-24",
    )
    fields.update(overrides)
    return tp.PerfResult(**fields)


def test_append_perf_row_creates_then_appends_one_table(tmp_path):
    path = tmp_path / "PERF_LOG.md"
    tp.append_perf_row(path, _result())
    tp.append_perf_row(path, _result(scenario="with|pipe", wall_s=2.5))
    text = path.read_text(encoding="utf-8")
    assert text.count("## PERF0 throttled runs") == 1
    assert text.count(tp._TABLE_HEADER) == 1
    rows = [line for line in text.splitlines()
            if line.startswith("| 2026-12-24")]
    assert len(rows) == 2
    assert "with/pipe" in rows[1]
    assert "1.234 s" in rows[0] and "hashlib loop" in rows[0]


def test_append_perf_row_keeps_other_tables_alone(tmp_path):
    path = tmp_path / "PERF_LOG.md"
    path.write_text("# Performance log\n\n| Date | Action |\n|---|---|\n"
                    "| 2026-01-01 | old row |\n", encoding="utf-8")
    tp.append_perf_row(path, _result())
    text = path.read_text(encoding="utf-8")
    # The old table is untouched and the new row is in the PERF0 table.
    assert "| 2026-01-01 | old row |" in text
    section = text.split("## PERF0 throttled runs")[1]
    assert "probe scenario" in section
    assert "old row" not in section


# ─── loud failure, never unthrottled ───────────────────────────────────────

def test_missing_systemd_run_runs_nothing(monkeypatch, tmp_path):
    marker = tmp_path / "ran.txt"
    monkeypatch.setattr(tp.shutil, "which",
                        lambda cmd, mode=None, path=None: None)
    with pytest.raises(tp.ThrottleUnavailable):
        tp.run_quota([sys.executable, "-c",
                      f"open({str(marker)!r}, 'w').write('x')"])
    assert not marker.exists()


# ─── the global path: refusal and restore ───────────────────────────────

def _fake_sysfs(tmp_path: Path) -> Path:
    root = tmp_path / "cpufreq"
    for name in ("policy0", "policy1"):
        policy = root / name
        policy.mkdir(parents=True)
        (policy / "scaling_governor").write_text("powersave\n", encoding="utf-8")
        (policy / "scaling_max_freq").write_text("2050000\n", encoding="utf-8")
    return root


def test_global_path_refuses_without_approval(tmp_path):
    root = _fake_sysfs(tmp_path)
    with pytest.raises(tp.GlobalThrottleNotApproved):
        tp.run_global([sys.executable, "-c", "pass"], approved=False,
                      sysfs_root=root)
    for policy in ("policy0", "policy1"):
        assert (root / policy / "scaling_max_freq").read_text().strip() == "2050000"


def test_global_path_restores_state_after_success_and_failure(tmp_path):
    root = _fake_sysfs(tmp_path)
    ok = tp.run_global([sys.executable, "-c", "raise SystemExit(3)"],
                       approved=True, sysfs_root=root, scenario="fake global")
    assert ok.exit_code == 3 and ok.mode == "global"
    assert "scaling_max_freq=1000000 kHz" in ok.realized
    for policy in ("policy0", "policy1"):
        assert (root / policy / "scaling_max_freq").read_text().strip() == "2050000"
        assert (root / policy / "scaling_governor").read_text().strip() == "powersave"


def test_global_state_restore_is_idempotent(tmp_path):
    root = _fake_sysfs(tmp_path)
    state = tp._GlobalState(root=root)
    state.record()
    state.apply(1.0)
    assert (root / "policy0" / "scaling_max_freq").read_text().strip() == "1000000"
    state.restore()
    state.restore()
    assert (root / "policy0" / "scaling_max_freq").read_text().strip() == "2050000"


# ─── real quota runs ───────────────────────────────────────────────────────

@needs_scope
def test_a_quota_run_observes_its_cpu_max_and_propagates_exit():
    cheap = tp.run_quota([sys.executable, "-c", "raise SystemExit(7)"],
                         scenario="exit code probe")
    assert cheap.exit_code == 7
    assert cheap.mode == "quota"
    assert cheap.wall_s > 0

    slept = tp.run_quota(
        [sys.executable, "-c", "import time; time.sleep(0.4)"],
        scenario="observed quota probe")
    assert slept.exit_code == 0
    assert "50000 100000" in slept.realized, slept.realized
    assert slept.cores == "0"


def _launch_tool(tmp_path: Path, sleep_s: float):
    """Start the CLI on a pid-writing sleeper; return (proc, pidfile)."""
    pidfile = tmp_path / "cmd.pid"
    script = (
        "import os, time\n"
        f"open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
        f"time.sleep({sleep_s})\n"
    )
    tool = subprocess.Popen(
        [sys.executable, str(Path(tp.__file__).resolve()), "--",
         sys.executable, "-c", script],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    deadline = time.time() + 15
    while time.time() < deadline:
        if pidfile.exists() and pidfile.read_text().strip():
            return tool, int(pidfile.read_text().strip()), pidfile
        if tool.poll() is not None:
            break
        time.sleep(0.1)
    raise AssertionError(f"tool command never started: {tool.communicate()}")


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _unit_state(unit: str) -> str:
    out = subprocess.run(["systemctl", "--user", "show", unit,
                          "-p", "ActiveState", "--value"],
                         capture_output=True, text=True, timeout=10)
    return out.stdout.strip()


@needs_scope
def test_sigterm_stops_the_scope_and_its_command(tmp_path):
    tool, cmd_pid, _pidfile = _launch_tool(tmp_path, 30)
    unit = f"rhemacast-perf-{tool.pid}.scope"
    try:
        assert _unit_state(unit) == "active"
        tool.send_signal(signal.SIGTERM)
        deadline = time.time() + 15
        while time.time() < deadline and _pid_alive(cmd_pid):
            time.sleep(0.1)
        assert not _pid_alive(cmd_pid), "command survived the tool's SIGTERM"
        assert _unit_state(unit) in ("inactive", "")
    finally:
        if tool.poll() is None:
            tool.kill()
        tool.wait(timeout=15)


@needs_scope
def test_sigkill_leaves_the_scope_only_until_its_command_ends(tmp_path):
    tool, cmd_pid, _pidfile = _launch_tool(tmp_path, 4)
    unit = f"rhemacast-perf-{tool.pid}.scope"
    tool.kill()  # SIGKILL: no finally block can run
    tool.wait(timeout=15)
    # The command itself is untouched and still inside its quota scope.
    assert _pid_alive(cmd_pid)
    assert _unit_state(unit) == "active"
    # When the command ends on its own, systemd collects the scope.
    deadline = time.time() + 20
    while time.time() < deadline:
        if _unit_state(unit) == "inactive" and not _pid_alive(cmd_pid):
            break
        time.sleep(0.25)
    assert not _pid_alive(cmd_pid)
    assert _unit_state(unit) == "inactive"
