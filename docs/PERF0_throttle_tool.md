# PERF0: a reusable, non-global CPU throttle for perf-sensitive polish tasks

Research note (item 0) plus the usage rules for later polish tasks (item 5).
Written against this machine on 2026-12-24. Kosher's requirement: measure
polish work at about 1 GHz equivalent without throttling the whole machine,
because he keeps working while the agent runs. A machine-wide frequency
change needs his explicit go-ahead for that specific run, defaults to off,
and must undo itself even on a crash.

Two different meanings of "throttle the CPU":

1. **Quota (default, process-scoped):** limit how much CPU time a process
   tree may use on a core. Nothing else on the machine is affected.
2. **Governor (opt-in, machine-wide):** limit how fast the CPU physically
   runs, for every process, until reset. Never applied without being asked
   for that specific run.

## Item 0: what this environment offers

### Mechanisms probed

| Mechanism | Present? | Usable by this agent process? | Evidence |
|---|---|---|---|
| cgroup v2 with `cpu` controller | Yes, mounted read-write at `/sys/fs/cgroup`; `cgroup.controllers` includes `cpu` | Root of the hierarchy is not writable (`mkdir /sys/fs/cgroup/rhemacast_probe` gives Permission denied as uid 1000) | `mount` shows `cgroup2 ... (rw,...)`; `cgroup.controllers` lists `cpuset cpu io memory ...` |
| Direct child cgroup under our own slice | Directory creation works under the delegated user slice | No. Enabling `cpu` in the leaf slice's `cgroup.subtree_control` fails, and the child has no `cpu.max` file to write | This process runs in `/user.slice/user-1000.slice/user@1000.service/app.slice/app-app...service`; `mkdir` there succeeds but `echo +cpu > cgroup.subtree_control` fails and no `cpu.max` appears in the child |
| User systemd scopes (`systemd-run --user --scope`) | Yes | **Yes. This is the default path.** | `systemd-run --user --scope -p CPUQuota=50% -p AllowedCPUs=0 -- sleep 20` created a scope whose `cpu.max` reads `50000 100000` (50% of one core), readable from `/sys/fs/cgroup/user.slice/.../app.slice/run-<id>.scope/cpu.max` while it runs |
| `cpulimit` | Not installed | No (and it would need a signal-stopping loop per process; a scope quota is cleaner) | `which cpulimit` finds nothing |
| `taskset` | Yes (`/usr/bin/taskset`) | Yes, for pinning; the tool pins through the scope's `AllowedCPUs=` instead so pin and quota live in the same cgroup | `which taskset` finds `/usr/bin/taskset` |
| cpufreq sysfs (governor and max frequency) | Yes, one policy per core under `/sys/devices/system/cpu/cpufreq/policy*`; governors offered: `performance powersave` | Readable, not writable as uid 1000 (`scaling_governor` and `scaling_max_freq` are root-owned mode 0644); `sudo -n` fails because sudo needs a password here | Writing either file is denied; `sudo -n true` prints "a password is required" |

So the quota path is `systemd-run --user --scope` with `CPUQuota=` and
`AllowedCPUs=`. The user manager creates the scope cgroup, sets `cpu.max`,
and removes the scope when its processes exit (`--collect`). If that ever
fails (no user manager, scope creation denied), the tool must fail loudly
and never fall back to an unthrottled run.

The global path can only run at all with interactive sudo (or as root). An
unattended agent run on this machine cannot apply it, which is one more
reason it stays opt-in and off by default.

### This machine's calibration

- CPU: Intel Core i5-9300H, 8 threads. `cpuinfo_max_freq` reports
  2400000 kHz (2.4 GHz nominal base), `scaling_max_freq` reports 2050000
  kHz, and under a pinned single-core busy loop `scaling_cur_freq` sat at
  1999990 to 2000515 kHz across repeated samples. The measured sustained
  single-core frequency is therefore **2.0 GHz**. That is the calibration
  constant the tool uses (`MEASURED_SINGLE_CORE_GHZ = 2.0`, dated
  2026-12-24): a 1 GHz target is a 50% quota of one core.
- Baseline workload (the tool's `--benchmark`, reused in item 4): a chained
  SHA-256 loop, `hashlib.sha256` over its own digest 1,000,000 times from a
  fixed seed. Deterministic output (`e8b5b308fa1e7680...`), pure CPU time in
  C, single-threaded. Three pinned (`taskset -c 0`) unthrottled runs on this
  machine: 2.70 s, 1.99 s, 1.83 s (mean 2.17 s, spread about plus or minus
  20 percent). The spread is real: at probe time the machine load average
  was 18.07 over one minute with other work running, and the frequency
  scales. A single run proves little; the tool's proof interleaves
  throttled and unthrottled runs and reports the spread.
- Quota math: `quota` on one core = `target_ghz / measured_ghz`. At the
  default 1 GHz target on this calibration that is 0.50, written to the
  scope as `CPUQuota=50%`, which systemd turns into `cpu.max` =
  `50000 100000`. For an explicitly multi-core task on N cores the quota
  scales to `N * target_ghz / measured_ghz` cores worth of CPU time
  (for example 200% for 2 cores at 1 GHz), and the report must say the
  task was measured multi-core.

Note on the older convention: `AGENTS.md` asks for a derived "value at
1.2 GHz" computed as measured milliseconds times 3.4. That factor bundles
clock ratio with the weaker target machine's per-clock speed and is kept
for the derived column. The quota tool instead limits real CPU time by the
measured clock ratio above and always prints the realized quota, so two
runs are comparable exactly when their realized quotas match. A derived
1.2 GHz estimate and a quota-limited run are different instruments; do not
mix their numbers in one comparison.

### Existing CPU limiting in this repo

- `AGENTS.md:154` defines the x3.4 derived 1.2 GHz value quoted above. It
  is arithmetic on a measured time, not a throttle.
- `docs/PERF_LOG.md` records Chrome DevTools Protocol
  `Emulation.setCPUThrottlingRate` at rate 4 for renderer frame work (for
  example the justify polish row). That throttles one page's renderer, not
  the machine and not a test process.
- No code in `tools/`, `core/`, `ui/` or `tests/` creates cgroups, calls
  `cpulimit` or `taskset`, or writes cpufreq files. The word "throttled" in
  `ui/widgets/status_bar.py` is GPU thermal telemetry display text,
  unrelated to CPU limiting.

## Item 5: how to use this in a polish task

(Added with the tool in item 1; kept here so future prompts have one place
to copy from.)

- Default, always: wrap the before and after benchmark commands with
  `tools/throttled_perf.py` at the default 1 GHz quota, one core, for
  example:

  ```
  venv/bin/python tools/throttled_perf.py --log-scenario "my polish: before" -- venv/bin/python -m pytest tests/test_my_polish.py -q
  ```

  The `--` separates the tool's flags from the command it runs. The tool
  prints the realized quota, the pinned core, the command's exit code and
  its wall time, and exits with the command's own code.
- Paste both runs' numbers (realized quota, pinned core, wall time) into
  the task report, and append one row per run to `docs/PERF_LOG.md` with
  `--log-scenario`. Lower wall time at the same realized quota is faster;
  comparing runs at different quotas is meaningless.
- If a run cannot create its scope, the tool fails loudly and prints no
  wall-time-as-throttled number. Never report an unthrottled run as
  throttled, and never silently rerun without the quota.
- The global governor path (`--global`) throttles the **whole machine**.
  A polish task may use it only when its prompt explicitly says Kosher
  approved a global throttle for that run, which only happens when Kosher
  states it himself. Without that, `--global` refuses to run. When used,
  the tool prints a visible warning, records the prior governor and
  max-frequency state, and restores it in a `finally` block, on Ctrl+C,
  and on crash (details in item 2 below).
- Multi-core exception: if the thing being measured is explicitly
  multi-core, pass `--cores N` (or `--core-list`), say so in the report,
  and read the scaled quota it prints. Default single-core pinning exists
  so a multi-threaded test cannot dodge the quota by spreading across
  cores.

## Item 2 note: the global path in this environment

The global path is implemented as a separate function (`run_global`) and a
separate flag (`--global`), both defaulting to off, and it refuses to run
unless approval is passed explicitly. On this machine it additionally
needs root (interactive sudo), because the cpufreq files are root-owned;
an unattended run will fail loudly at that point rather than change
anything. That limitation is accepted here: the quota path is the default
and the only path an automated polish prompt needs.

## Item 4: proof results (2026-12-24)

Interleaved runs of the built-in benchmark (1,000,000 chained SHA-256),
pinned to core 0, unthrottled and at the default 1 GHz quota alternating
so machine drift hits both equally. All six rows are in `docs/PERF_LOG.md`
under "PERF0 throttled runs", appended by the tool itself.

| Run | Unthrottled wall | 1 GHz quota wall (cpu.max 50000 100000) |
|---|---|---|
| 1 | 1.930 s | 3.803 s |
| 2 | 1.831 s | 4.012 s |
| 3 | 2.216 s | 4.014 s |
| Mean | 1.992 s (spread 1.83 to 2.22, about plus or minus 10 percent) | 3.943 s (spread 3.80 to 4.01, about plus or minus 3 percent) |

Mean ratio 1.98, against the 2.00 the 50 percent quota predicts. Every
throttled run is slower than every unthrottled run. The digest output was
identical in all six runs.

Side-by-side scope proof: an unrelated pinned loop on core 3 (same
SHA-256 chain, different seed) took 2.36 s alone and 2.59 s while the
quota benchmark ran on core 0 (that benchmark itself took 4.146 s). The
other process kept full speed within the machine's normal noise; the
quota slowed only its own scope.

Forced-kill cleanup (`tests/test_perf0_throttle_tool.py`):

- SIGTERM to the tool: the scope unit is stopped, the command (and any
  grandchildren) die with it, the cgroup is gone. Covered by
  `test_sigterm_stops_the_scope_and_its_command`.
- SIGKILL to the tool: no cleanup code can run, so the scope and its
  command keep running under the quota until the command ends on its own;
  systemd then collects the cgroup (observed inactive and removed about
  a second after the command finished, with `cpu.max` intact at
  `50000 100000` throughout). Covered by
  `test_sigkill_leaves_the_scope_only_until_its_command_ends`.
- Normal exit and command crash: the `--collect` scope is removed by
  systemd; the tool also stops the unit in its `finally` block.
