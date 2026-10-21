# Fogitos — Fog of War Chess

MIT 6.7980 project workspace. Our research direction is to extend ideas from
[Obscuro](https://arxiv.org/abs/2506.01242) with opponent modeling, adaptive search
allocation, and eventually learned evaluation through self-play.

**Heuristic baseline (`agent/`):** an experimental bot that tracks up to 256 possible hidden
positions, filters them against observation history, and scores a common move
using estimated king danger. If its belief set empties, it reports this and falls
back to visible information and remembered threats. The first evaluation is in
[the experiment report](docs/experiment-2026-10-20.md).

This is a one-step heuristic baseline, not an Obscuro reproduction or equilibrium
solver. Opponent priors are hand-designed; learned models and adaptive multi-ply
search are not part of that baseline. The uploaded random starter is **inactive**. Rated Elo
belongs to the team across versions; validation games are unrated.

**Paper reference (`reference/`):** a separate reconstruction with full position
enumeration, a sampled persistent search tree, PCFR+, order-two unfrozen subgames,
Resolve/Maxmargin gadgets, growing-tree expansion, Stockfish 14 and partial
purification. Read the [fidelity audit](docs/obscuro-fidelity.md) before using it:
this is not the authors' code or a verified reproduction of their playing strength.
Both the reference and adaptive extension now have standalone **C++17 executables**:
rules, belief tracking, search, regret updates, tree reuse, direct Stockfish UCI
communication, and protocol handling all run natively. Python implementations
remain as correctness oracles. Historical repetition and reconstruction conventions
remain limitations. The reference is not included in the submission ZIP.
The [first reference benchmark](docs/obscuro-reference-benchmark-2026-10-20.md)
finished 5–5 against our heuristic, with all five losses due to time forfeits.

## Start here

Requires Python 3.14, [uv](https://docs.astral.sh/uv/), Bash and Make.

```sh
make setup
make check                 # upstream tests, games in both colors, submission ZIP
.venv/bin/python scripts/match.py --pairs 10 --seed 10
make scenarios             # controlled hidden-attacker decision diagnostics
.venv/bin/python benchmarks/simulate.py --candidate belief --opponent capture --pairs 20 --seed 2001
# Build the pinned Stockfish evaluator, then compare the reference to our baseline:
make reference-setup
bash run_reference.sh --seconds 1 --seed 1  # C++ strict reconstruction
bash run_research.sh --seconds 1 --seed 1   # C++ adaptive extension
.venv/bin/python benchmarks/reference_match.py --pairs 5 --seed 3001 --seconds 1
```

Building the research agents also requires a C++17 compiler. Their runtime needs
only the native `obscuro` and `stockfish14` binaries; Python is used for setup,
testing, and benchmarking. The reference-match harness defaults to C++; select
`--implementation python` or `--opponent-implementation python` for oracle comparisons.

`make match` runs our agent against the course's capture-preferring baseline at
180 seconds + 2 seconds per move. Seeds and colors are paired; summaries record
the Git commit, working-tree state, time control, outcomes and protocol failures.
Replays and summaries go into ignored `results/` directories. The faster
`benchmarks/simulate.py` uses the same official rules in-process, passes only
observations to agents, and charges observation processing to their clocks.
Both harnesses run trusted code without the arena's CPU/memory sandbox.

```sh
make package               # dist/fogitos.zip; run.sh is at the ZIP root
bash run.sh --seed 1       # persistent stdin/stdout agent, waits for referee input
bash run.sh --policy random --seed 1  # original policy for comparisons
.venv/bin/python scripts/replay.py data/replays/2z9k6skx.json --ply 174 --view white
```

The package script uses an explicit file allowlist. Add new agent modules and
weights to that list as the implementation grows. It never uploads or activates
a bot. Arena activation is a separate step on the
[submission page](https://www.mit.edu/~6.7980/fow/?tab=submit).

## Layout

- `agent/bot.py`: persistent protocol entry point, configuration and diagnostics.
- `agent/belief.py`: bounded hidden-state hypotheses and explicit depletion tracking.
- `agent/policy.py`: common-action scoring, king-risk penalty and fallback policy.
- `native/`: complete C++ reference/adaptive agents, shared solver, direct UCI client, and rules.
- `reference/`: preserved Python reconstruction used as a differential oracle.
- `research/`: preserved Python adaptive controller and checkpoint-recovery oracle.
- `benchmarks/`: paired simulations, component comparisons and synthetic diagnostics.
- `tests/`: observation-history, belief and tactical regression tests.
- `vendor/mit-starter/`: unmodified official referee, move generator, tests and examples.
- `scripts/`: paired matches, packaging and replay inspection.
- `docs/`: development plan, replay observations, starter provenance and validation.
- `data/replays/`, `results/`, `dist/`: local artifacts, excluded from Git.

## Protocol and rules that matter

Read `fow` and the color/time-control header, then flush `ready` within 15 seconds.
Both players receive a 64-character observation before every ply. Only respond
with `move <uci>` after a numeric clock prompt. Debug output goes to stderr.

Unknown (`?`) squares are not empty squares. A legal move can still lose immediately
if it leaves our king capturable. The opponent's last move is not announced;
track observation history, castling rights and en passant. The starter's
`ObservationTracker` handles own rights and en passant; our belief tracker
separately estimates hidden enemy positions. A surviving sampled set can still
exclude the true board. Its risk estimates are not safety guarantees.

The arena uses Linux amd64, Python 3.14.8, 4 GiB per bot, and two physical CPU
cores/four threads shared by both bots. The opponent is paused during our turn.
Builds and games have no network. See the vendored
[starter guide](vendor/mit-starter/README.md) for the full limits.

## Team access

Team name: **Fogitos**. The team token is in the October 4 email from Gabriele
Farina titled **[6.7980] Fog of War registration**. Keep it out of source code,
replays, logs and submission archives. No credential is required for local work.
`.env*` and `.secrets/` are ignored if local credentials become necessary later.

See [the plan](docs/plan.md), [gameplay notes](docs/gameplay.md),
[validation](docs/validation.md), and [AI assistance log](AI_USAGE.md).

For the Obscuro reconstruction and the new Fogitos research bot, run
`make reference-setup` to build the pinned Stockfish engine and the native
agents. See [the fidelity audit](docs/obscuro-fidelity.md) for the distinction
between the strict reference and our resource-aware extension. The existing
submission ZIP still contains the earlier lightweight heuristic; native research
assets are local experiments and have not been uploaded.
The [native and clock study](docs/native-and-clock-study-2026-10-20.md) records
the new implementation, all local match outcomes and the remaining fidelity gaps.
The [checkpoint study](docs/checkpoint-recovery-2026-10-20.md) profiles the
remaining Python work and tests optional belief recovery
(`research/bot.py --recovery-checkpoints 2`). Recovery is disabled by default;
the shared terminal-check optimization applies to both research bots.
The [C++ port report](docs/cpp-port-2026-10-20.md) records the complete rewrite,
differential validation, timings, and fresh local games.
The [belief and opening study](docs/belief-sampling-study-2026-10-20.md) adds
80 games, 96 matched-history reconstructions, and paper-informed research
directions. None of its challengers established a strength improvement; all new
experimental switches remain disabled by default.
The [knowledge study](docs/knowledge-study-2026-10-20.md) tests opponent-weighted
particle beliefs, threat-based retention, observation-consistent continuations,
and a risk check on continuation overrides. It separates screening, fresh-seed
confirmation, longer search budgets, and short-clock checks across 128 games.
Prediction quality improved, but no challenger established stronger play.
These features remain opt-in; the original Adaptive remains the default.

The [public arena scouting study](docs/arena-scout-2026-10-20.md) examines 110
top-team replays, mixed opening choices, castling, and hidden-defender traps.
Its 16-game opening screen did not establish an improvement. The reproducible
collector and replay analysis support ongoing scouting; experimental opening
flags remain disabled by default.

The [October 21 scouting update](docs/arena-scout-2026-10-21.md) adds 28 new
replays and a small exact-belief fixture for an invisible queen threat.

The [search and learned-value study](docs/search-and-value-study-2026-10-20.md)
tests smaller root budgets, threat-directed expansion, and a fitted leaf evaluator.
Its prospective match screens are in progress. It includes calibration and
nonfog controls, frozen game splits, and fresh-seed confirmation before promotion.
These experiments remain opt-in, and the incumbent has not changed.
