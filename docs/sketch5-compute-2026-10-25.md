# Sketch5 compute migration

> Historical migration record. As of the October 27 repository handoff, local
> execution is also supported and Make defaults to local. Use `COMPUTE=sketch5`
> to select this backend; see [current development instructions](development.md).

The user authorized moving builds, tests, training and matches to Sketch5.
The private workspace is `/mnt/md0/jcliu/fog-of-war`, on server-local storage.
The laptop remains the editing and replay-viewing client. Jobs are detached
from SSH and do not require the laptop to stay awake. Fetching fresh results
does require an authenticated SSH control socket.

## Commands from the local repository

```
make remote-status
make remote-fetch
make viewer
python3 scripts/remote_compute.py logs --id sketch5-depth-v1
```

`remote-fetch` incrementally copies server study results and job logs, then
refreshes remote status. Open http://127.0.0.1:7980/experiments afterwards.
The viewer labels server games separately and treats status older than two
minutes as unknown. It never mistakes a server PID for a laptop process.
It does not automatically poll SSH or resume either paused automation.

To submit a new bounded job after reviewing current jobs:

```
python3 scripts/remote_compute.py run --id UNIQUE_JOB_ID -- .venv/bin/python PATH_TO_SCRIPT.py ARGS
```

The worker acquires the shared compute slot automatically. Use `--managed-lock`
only for a reviewed runner that acquires the same slot itself, such as the depth
runner. Make's heavy targets dispatch to Sketch5; `make test` queues a remote
test job and returns its log location. Use unique job IDs; existing IDs are
rejected, even if completed. To upload reviewed source changes, run
`make remote-upload` only when the worker is idle; its source lock prevents
overwriting a running job's source. Deployment includes uncommitted sources,
with a SHA256 transfer manifest, excluding secrets, virtual environments and
Mac executables. A server Git snapshot is explicitly distinct from the original
local commit; `transfer-manifest.json` records origin and dirty file hashes.

Connection settings are local and ignored in `.remote-compute.json`. If the
socket expires, reconnect interactively using its SSH config and leave that
terminal open. The client fails closed instead of retrying credentials.

If the user has reconnected but the recorded socket is absent, inspect
`ssh -G -F <configured-file> sketch5` locally and compare its resolved
`controlpath` with `.remote-compute.json`. The SSH `%C` hash can change with
the local connection context. On October26 the new authenticated master
used a different path; updating only the ignored `controlSocket` setting
restored access. Verify the resolved socket exists and the master with
`ssh -O check`; do not initiate credential retries or assume login failed.

## Resource and scientific controls

Two physical EPYC cores and their SMT siblings (126,127,254,255), nice10,
8GiB per-process address-space ceiling, two build workers, no GPU usage.
This is shared hardware, not a reservation or a reproduction of the arena's
per-bot memory and pause/resume sandbox. The private runtime is Python3.14.0,
with uv0.9.5, pinned chess dependencies, Stockfish14 at its existing pinned
commit and NNUE checksum. Linux binaries receive fresh build hashes.

The existing Mac depth attempt stopped at14 games (6W/1D/7L,6.5points), with
zero forfeits but five native/referee clock discrepancies in seed47107.
All evidence remains intact. Unstarted Mac seeds47108–47112 are superseded by
the separate Linux screen; scores are never combined across machines.

The unchanged candidate uses Stockfish depth4 at120+ seconds, depth2 at40+,
depth1 below40, with one-second outer search,256 worlds,4096 retained worlds,
capacity1million and recovery disabled. The protocol was recorded before server
games in `benchmarks/plans/sketch5-depth-2026-10-25.json`:

- Build the current source and both frozen Linux equivalents; run official and
  project tests, depth/cache/deadline tests, and eight fixed-work parity decisions.
- Eight short-clock safety games, seeds48001–48004, both colors,5+.05. Require
  zero candidate forfeits and clean clock audits.
- Twenty-four screen games, seeds48101–48112, both colors,180+2. Complete the
  screen before selection; require15/24 points, zero candidate forfeits and
  clean clock audits. Count all failures and preserve partial runs.
- No automatic confirmation or promotion. A future100-game confirmation,
  >=60% points and paired95% lower bound above50%, replication and opponent
  checks remain required.

The root128 confirmation stays stopped and both automations remain paused.
No uploads, external publishing, or bot defaults change during migration.

## October26 GPU pilot authorization

The user subsequently authorized one GPU and CPUs for a learned attacker.
The optional `--gpu-pilot` remote-worker profile is limited to the protocol in
`benchmarks/plans/sketch5-attacker-2026-10-26.json`. It checks the registered
GPU is idle, takes an advisory GPU lock as well as source/compute locks, limits
CUDA allocator memory to8GiB in the trainer and monitors aggregate process-tree
RSS against32GiB. The RSS check is a polling watchdog, not a kernel quota.
CUDA requires large virtual mappings, so only this profile omits RLIMIT_AS.
The original CPU-only profile remains unchanged. Owned-descendant cleanup and
a six-hour wall limit protect against orphan training/engine processes.

Training uses four pinned CPU lanes and a separate Python3.10/PyTorch2.9.1
environment. The round-capped training opponent is cheaper than the full
incumbent; training results are never presented as strength scores. Full-budget
180+2 evaluations remain sequential. Both automations remain paused.

## Completed Linux depth screen

Fetched2026-10-25T22:45Z:24/24 games,13 wins,3 draws,8 losses,14.5points.
No forfeits or clock anomalies;72 fallback decisions out of1223. All recorded
screen decisions used depth4, so this sample did not exercise the lower clock
thresholds. It narrowly misses the prespecified15-point gate; no confirmation
or promotion is authorized by this result. The sequential worker exited0.

The next detached job is the1/2/4-lane calibration followed conditionally by the
private-history tree-reuse diagnostic. It first runs gate tests and a separate
engineering preflight. Timeout cleanup includes the referee bots' separate process
groups. Fixed Linux artifacts and the completed screen remain unchanged.
