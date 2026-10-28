# Fog of War chess research

An Obscuro-inspired Fog of War chess bot, a controlled experiment harness, and a
local replay/experiment viewer for MIT 6.7980. The project asks whether better
belief maintenance, search allocation, or learned policies improve play under
partial observability and a real game clock.

**The benchmark remains the frozen native Adaptive bot.** New features are
isolated, opt-in experiments; none of the recent Linux candidates has earned a
default promotion. This is a research implementation, not the authors' official
Obscuro code or a claim of full paper reproduction.

## Start here

| What you want | Read |
| --- | --- |
| Understand the bot, beliefs, search, and fallbacks | [Architecture](docs/architecture.md) |
| See what worked, failed, or is still running | [Research status](docs/research-status.md) |
| Set up, inspect jobs, or contribute code | [Development guide](docs/development.md) |
| Restore historical sources, replays, and results | [Evidence and artifacts](docs/artifacts.md) |
| Find detailed reports and papers | [Documentation index](docs/README.md) |
| Understand benchmark gates and experiment layout | [Benchmark guide](benchmarks/README.md) |

## Browse the experiments locally

From the repository root, using standard-library Python 3.10 or newer:

```sh
# A fresh clone has a compressed evidence archive instead of a populated results/.
python3 scripts/research_archive.py restore
python3 scripts/visualize.py
```

Open [the experiment log](http://127.0.0.1:7980/experiments) or
[the replay viewer](http://127.0.0.1:7980/). The viewer supports full-board and
player-private perspectives, stepping through moves, clocks, and bot telemetry.
It reads saved files; it does not launch experiments or poll SSH. Restored progress
is a dated snapshot, not a live status signal.

Existing workspace with newer results: do **not** restore over them. The restore
command refuses conflicting files; use a separate checkout or `--destination`.
See [artifact instructions](docs/artifacts.md).

## The implementations

| Entry point | Purpose |
| --- | --- |
| `run.sh` → `agent/` | Early Python heuristic bot and packaging smoke tests |
| `run_reference.sh` → native `--mode reference` | Paper-oriented search reconstruction |
| `run_research.sh` → native `--mode research` | Adaptive controller with clock guards and fallback policy |
| `reference/`, `research/` | Python reference implementations, native bindings, and research policies |
| `benchmarks/<idea>/` | Isolated patches, probes, audits, and tests for experimental candidates |

The working `native/` tree contains later opt-in experiments. For an **exact
benchmark comparison**, use the frozen source/runtime identifiers in the protocol,
not whichever binary happens to be built from HEAD. Linux incumbent sources are
archived at `results/sketch5-2026-10-25/incumbent`; the original Mac reference is
`results/arena-openings-v1`. Their scores and binary hashes are kept separate.

## Run locally or on Sketch5

**Local execution is supported and is Make's default.** On macOS or Linux, install
Python 3.10+ for tooling, `uv`, Make and a C++17 compiler (Xcode command-line tools
on macOS; GCC on Linux). The setup target creates a Python 3.14 environment.

```sh
make setup
make test                     # Python/referee checks; native tests may skip until built
make reference-setup          # Pinned Stockfish + C++ bot; initial build downloads sources/NNUE
make test                     # Includes available native integration tests
make research-match           # Current Adaptive vs capture baseline, one color-balanced pair
make viewer
```

For a short local smoke game, not a strength evaluation:

```sh
make research-match SECONDS=0.1 WORLDS=32 MAX_PLIES=40 BASE_TIME=15 INCREMENT=0.1
```

**Sketch5 is our shared compute backend**, not a dependency for local use. Add
`COMPUTE=sketch5 JOB_ID=your-unique-id` to dispatch a build/test/match there:

```sh
make test COMPUTE=sketch5 JOB_ID=collaborator-check-01
make remote-status
make remote-fetch
```

Both paths serialize compute through the repository lock. Do not use `make -j`
for timed work or run builds beside a match. Close a local casual-play server if
it owns the slot before starting another local job. Remote sources remain locked
while a job runs; local edits do not affect that deployed job until uploaded.

Our registered research cohorts continue on Sketch5, with Linux results kept
separate from local/Mac runs. The [development guide](docs/development.md) covers
configuration, custom runs and prerequisites. Never rerun historical runners just
to explore the repo: many allocate fixed seeds and advance through gated stages.

A fresh clone contains source, protocols, tests, viewer assets, and a sharded,
compressed evidence archive. Executables, virtual environments, credentials,
large belief dumps, and trained binary weights are excluded. Rebuilding creates a
new runtime and requires new provenance for comparisons. [Artifact details](docs/artifacts.md).

## Repository map

- `native/`: C++ rules, belief enumeration, evaluator bridge, search, and controller.
- `agent/`, `reference/`, `research/`: Python bots, bindings, and learning code.
- `benchmarks/`: experiments, locked protocols, audits, and compact evidence.
- `scripts/`: setup, remote worker/client, packaging, archive tools, and local servers.
- `tests/`: Python regression checks; native tests also live beside their C++ code.
- `viewer/`: replay, experiment dashboard, and casual-play interfaces.
- `docs/`: architecture, current status, methods, and dated research reports.
- `vendor/mit-starter/`: unchanged course referee and starter assets.
- `results/`, `reference/assets/`, `.build/`, `dist/`: generated, ignored work products.

## Attribution and research honesty

Based on [Obscuro](https://arxiv.org/abs/2506.01242), with a pinned Stockfish 14
engine and the course referee. See [reproduction limits](docs/obscuro-fidelity.md),
[upstream provenance](docs/provenance.md), and [AI assistance log](AI_USAGE.md).
Starter assets retain their supplied licenses; this repository does not assert a
new blanket license. Keep course/private artifacts private unless redistribution
has been explicitly authorized.
