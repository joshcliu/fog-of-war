# Development and onboarding

For the full local test suite, use `make setup PYTHON_VERSION=3.12`, then `uv pip install --python .venv/bin/python -r requirements-tests.txt` and `make test`. PyTorch is used by the historical learning tests.

Run commands from the repository root. Local macOS/Linux execution is supported. Sketch5 is our shared research
backend; no credentials or private SSH configuration are shipped here.
For an overview of the data flow, read [architecture](architecture.md) first.

## Inspect without running bots

Python 3.10+ is enough for the standard-library viewer and archive tools:

```sh
python3 scripts/audit_repository.py
python3 scripts/research_archive.py restore     # Fresh checkout only
make viewer
```

The audit parses Python/JSON, checks maintained documentation links, scans for
obvious credential literals, and validates archive hashes. It does not execute
bot code, compile native code, run regression tests, or contact Sketch5.

The experiment dashboard is at `http://127.0.0.1:7980/experiments`; individual
replays are at `/`. The dated JSON records and protocols are the authoritative
record for studies not yet given a dedicated dashboard card. Private perspective
views hide board information the player did not receive.

## Local setup and matches

Install `uv`, Make, Git, curl and a C++17 compiler. On macOS the compiler comes
with Xcode command-line tools; on Linux use GCC. The Make setup creates a Python
3.14 virtual environment with the course referee dependencies. No SSH is needed.

```sh
make setup
make reference-setup   # Stockfish 14/NNUE download and native compilation
make test
make research-match PAIRS=1 SEED=900001
make viewer
```

`research-match` runs the current Adaptive source against the capture baseline;
`reference-match` runs paper-oriented reference mode against the heuristic bot;
`match` runs the early Python heuristic against the course capture baseline.
These are convenient local comparisons, not the frozen-incumbent research screen.
Every match creates a timestamped results directory. Adjust `PAIRS`, `SEED`,
`SECONDS`, `WORLDS`, `BASE_TIME`, `INCREMENT`, and `MAX_PLIES` as appropriate:

```sh
make research-match SECONDS=0.1 WORLDS=32 MAX_PLIES=40 BASE_TIME=15 INCREMENT=0.1
```

That deliberately shortened example is a smoke check, not evidence of strength.
For a custom command, use the same compute lock:

```sh
python3 benchmarks/compute_slot.py --label 'local custom match' -- \
  .venv/bin/python benchmarks/reference_match.py --candidate research \
  --opponent research --pairs 1 --seed 900101 --seconds 1
```

Do not wrap a runner that already acquires the lock (for example `--stage all`
study runners) in a second lock. Do not set Make's internal `FOW_COMPUTE_HELD`
flag yourself or run timed work with `make -j`. A local casual-play server holds
the slot for its lifetime: stop it normally before another local job. GPU training
has additional dependencies and hardware assumptions; the historical Sketch5
GPU runner is not a portable laptop training command.

Native binaries are rebuilt for the host. Their manifests record source/compiler
identity, so keep Mac/Linux scores separate. To reproduce a frozen source variant,
restore its sources first and create a separately named build/output; do not
replace historical runtime hashes or reuse old scored seeds.

For a newly registered long local study whose runner already owns the compute
lock and watchdog, launch it with the study's qualified Python interpreter:

```sh
PATH_TO_QUALIFIED_PYTHON scripts/local_study_dispatch.py --plan benchmarks/plans/NEW_PLAN.json
```

This detaches the supervisor from the interactive chat tool. The plan must name
its runner, unique ID, output and wall budget. Dispatch refuses an existing output
or job ID. Inspect `results/local-jobs/ID/state.json` and `run.log`, then the
study's own progress and audits. Confirm the recorded supervisor/runner PIDs are
still live before treating a running status as current. A vanished supervisor
requires review; do not relaunch the same study or overwrite its partial evidence.
The dispatcher adds no compute permission and does not replace source checks,
the compute lock, resource limits or scientific gates inside the study runner.

## Connect to the existing research server

1. Obtain your own authorized SSH access to Sketch5. Do not share passwords,
   forward another person's credentials, or commit an authenticated socket/config.
2. Copy `.remote-compute.example.json` to the ignored `.remote-compute.json` and
   supply your SSH alias, config path, existing control socket and workspace root.
   A new collaborator should use their own workspace unless explicitly sharing
   ownership of the existing experiments.
3. Authenticate interactively in Terminal and leave that session open. The tool
   checks the existing master connection and fails closed if it has expired.
4. Inspect status before any mutation:

```sh
make remote-status
python3 scripts/remote_compute.py logs --id EXISTING_JOB_ID
make remote-fetch
```

Versioned GPU-learning supervisors use a dedicated read-only status reader:

```sh
python3 scripts/remote_learning_status.py --id EXISTING_LEARNING_JOB_ID
```

It verifies the exact supervisor script and job arguments. The historical
remote-compute status reader recognizes only its original worker and may label
a live versioned learning supervisor stale. Use the dedicated reader before
considering any restart; selective fetching still uses remote_compute.py.

Detached jobs can survive a laptop shutdown or SSH expiry. Failed status is not
evidence that a job stopped. For a study whose output directory matches its job ID,
`python3 scripts/remote_compute.py fetch --fetch-study sketch5-YOUR-STUDY-ID`
fetches just that existing study and job record, plus current status.
Fetch is one-way and does not delete local evidence;
never restore an old archive over fresh fetched files.

For a live confirmation, copy only closed records into a new immutable directory:

```sh
python3 scripts/remote_compute.py snapshot-games --id EXISTING_JOB_ID --snapshot-stage confirmation --limit 8
```

This read-only client operation does not upload source or disturb the worker's
locks. Confirmation snapshots select recent successful closed games without
filtering on score and include raw telemetry and launcher commands. Use them for
integrity checks, never feature tuning or a cohort score. Failed and pending
attempts remain in the canonical ledger; fetch that full ledger after the worker
terminates before drawing a strength conclusion.

**Compute policy updated November 11:** independent Sketch5 games should run in
parallel, using as much available CPU/GPU capacity as improves research throughput.
The earlier sequential-only, four-lane and pilot-only GPU restrictions are
superseded by the user's instruction in [AGENTS.md](../AGENTS.md). Exact arena
hardware parity is not a prerequisite. Record resource allocation, host load,
clocks, completed work and failures; adapt concurrency to actual throughput and
memory availability. Historical load thresholds must not indefinitely block new
throughput studies.

Some existing workers still implement the historical two-core/SMT, nice-10,
8 GiB profile or serial scheduling. The documentation change does not reconfigure
them. A new parallel runner must allocate independent worker outputs and resources
under the parent compute lock. Continuing a frozen serial study requires a dated
resource amendment and new execution manifest, preserving completed games and
running only unplayed seeds; this compute amendment is already authorized.
A different account/host still requires review of workspace ownership and resources.

## Build and test on Sketch5 (optional)

On the configured server, explicitly select the Sketch5 backend. Plain `make test`
runs locally; `COMPUTE=sketch5` dispatches through the remote worker:

```sh
make remote-status
# Only after the server/source lock is idle and the changes have been reviewed:
make remote-upload
make test COMPUTE=sketch5 JOB_ID=YOUR_UNIQUE_TEST_JOB
make reference-setup COMPUTE=sketch5 JOB_ID=YOUR_UNIQUE_BUILD_JOB
```

When a local study is writing results, transfer only the new remote protocol's
pinned inputs with `python3 scripts/remote_compute.py upload --upload-plan
benchmarks/plans/NEW_PLAN.json`. Repeat `--upload-plan` for multiple prepared
studies. This excludes unrelated live telemetry and preserves server-owned
outputs. The normal remote source lock and per-study provenance checks still
apply. Archive hashes are computed from the exact captured bytes.

These commands return after dispatch; inspect job status/logs for completion and
exit code. A local dispatch success is not a passed test. `make test` runs official
referee and project Python suites. Some native integration tests skip if their
engine/library has not been built; check the logs for skips. Protocol preflights
also compile and execute their own C++ tests, oracle audits and parity checks.

A new server workspace needs Python 3.14, `uv`, a C++17 compiler, Make, Git, curl,
and the dependencies in `requirements.txt`. The optional offline evaluator adds
`requirements-research.txt`; GPU pilots have separately pinned environments in
their setup scripts. Bootstrap installation must also run through the worker and
its compute lock. `scripts/setup_stockfish.py` pins Stockfish 14 and the NNUE
checksum; `scripts/build_native.py` builds the current native tree and test
executables. **Do not use `scripts/setup_sketch5.py` as a generic installer:** it is
a historical migration runner that also launches the registered depth study.

`make package` builds the early Python heuristic submission. It does not package
the native research incumbent or make an arena upload. Native research execution
requires the matching engine, library and bot assets under `reference/assets/`.

## Add an experiment

Keep the frozen incumbent and current job untouched. Put an independent candidate
under `benchmarks/<idea>/`, with a builder/probe/audit and focused tests. Current
builders deliberately patch exact frozen parent sources and fail if the expected
source text is absent. They are not general-purpose migrations to arbitrary HEAD.

Before running: write a new `benchmarks/plans/<study>.json` with the hypothesis,
parent/hash requirements, flags, clocks, resource limits, fresh seeds, safety and
selection gates, and stopping rule. Record how the change could fail. Use a new
output directory and job ID. Read [benchmark rules](../benchmarks/README.md).

A runner that owns `compute_slot` uses:

```sh
python3 scripts/remote_compute.py run --managed-lock --id UNIQUE_JOB_ID -- \
  .venv/bin/python -u benchmarks/YOUR_REVIEWED_RUNNER.py
```

Do not copy this command with a historical runner or fixed old seeds. Some
`--stage all` runners advance automatically; inspect the protocol first.
Every build, test, training run and timed match must hold the compute lock on its
host. Existing registered cohorts continue on Sketch5; local development does not
change their environment or authorize mixing their results.
Source uploads are forbidden while the source lock is held. Concurrent timed games
are authorized under the coordinated resource policy above. Parameter fishing,
failed-seed rerolls and unapproved default changes remain prohibited.

## What belongs in Git

Track code, tests, protocols, documentation, viewer assets, and the deliberate
compressed evidence handoff. Keep runtime outputs in ignored `results/` and
`reference/assets/`; archive reviewed evidence explicitly. Do not commit `.env`,
SSH material, tokens, `.remote-compute.json`, virtual environments or executables.
Preserve upstream attribution and `AI_USAGE.md`. GitHub publication and arena
submission remain separate actions requiring authorization.
