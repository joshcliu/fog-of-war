# Setup validation

October 19, 2026 (America/New_York).

- Local environment: macOS, CPython 3.14.0, `python-chess==1.999`, `chess==1.11.2`.
- `make test`: all **13 upstream tests passed**, covering legal move generation,
  castling, en passant inference, hidden blockers, promotions, repeated games
  and protocol behavior.
- `make match`: two games against MIT's capture-preferring baseline, one in each
  color at 180+2, seed 1. Our random starter lost normally in 31 and 44 plies.
  Neither game had a protocol failure. These games verify integration, not strength.
- `make package`: created `dist/fogitos.zip` with `run.sh` at its root and only
  allowlisted runtime files. No model or trained policy is included.
- Extracted that ZIP into a fresh temporary directory and ran both packaged
  agents with the project's interpreter, without the development `PYTHONPATH`.
  The game completed normally in 19 plies with no protocol failure.

At setup time, the arena's exact Linux amd64 / Python 3.14.8 sandbox had not been
exercised by an upload. GitHub CI runs the same checks on Ubuntu/Python 3.14.

## Original starter upload

October 19, 2026, 23:41 EDT: uploaded Fogitos v1, the random starter, without
activation. Both arena validation games passed (normal king-exposure losses,
21 and 16 plies). Status: ready to activate, team Elo 1500, zero rated games.
Validation does not establish playing strength. The team was left inactive.

## Belief candidate

October 20, 2026. This candidate has not been uploaded or activated.

- `make check`: all **23 tests passed** (13 upstream, 10 new). New tests cover
  observation timing, visibility-mask evidence, survival after our move,
  normalized bounded sampling, explicit depletion, deterministic decisions and
  hidden/visible king threats.
- Two subprocess games against the official capture baseline completed normally
  in 40 and 13 plies, with the candidate winning in both colors.
- The actual ZIP was extracted into a new temporary directory and run with a
  clean `PYTHONPATH` against the official baseline in both colors. Both games
  completed normally in 26 and 49 plies. This check is now part of `make check`.
- 280 held-out in-process games: no illegal moves or time forfeits. Four synthetic
  hidden-attacker templates, 16 symmetry/color variants, 20 tie seeds per policy.
  See [the experiment report](experiment-2026-10-20.md) for results and limitations.
- Candidate ZIP SHA256:
  `7b350cd95b5c3ba93c7e2409d09702d671ab1b5eb1b7b4019d9221dd571ab584`.

The original MIT vendor directory is unchanged. Local and Ubuntu CI checks do
not reproduce the arena's process-freezing, CPU and memory sandbox.

## Paper reference

October 20, 2026. Independent reconstruction on branch `obscuro-reference`;
not uploaded or activated, and excluded from the original submission ZIP.

- Fifteen new checks cover Kuhn poker, matching pennies, subgame objectives,
  counterfactual gifts, off-path carryover, perfect recall, expansion variance,
  purification, position enumeration, native evaluation and both-color protocol.
- After 6,000 alternating solver iterations, Kuhn poker's value is
  `-0.05555555555555561` (exact value `-1/18`). Exhaustively enumerated pure
  best responses give a last-iterate Nash gap of `2.8e-17` in this test.
- Native Stockfish 14 integration checks pass locally. Linux CI independently
  built the pinned source and NNUE and passed all fifteen reference checks.
- The existing upstream, heuristic, packaged-bot and subprocess checks also
  passed in [CI](https://github.com/joshcliu/fog-of-war/actions/runs/39372913675).
- Local `make check` passed all 38 tests and both sets of two games. The original
  submission ZIP hash remains unchanged. Ten reference games finished 5–5;
  all five losses were time forfeits. See the [benchmark report](obscuro-reference-benchmark-2026-10-20.md).
- See [the fidelity audit](obscuro-fidelity.md) for scope: these checks do not
  establish equivalence to the authors' bot or its published playing strength.

## Native reference and adaptive Fogitos

October 20, 2026. Bot code through `2a83352`.

- Local `make check`: **50 tests passed**, plus both subprocess games and both
  games using the extracted original submission ZIP. ZIP bytes are unchanged.
- Native rules were checked against the official referee on more than 1,000
  reachable positions and every successor, and complete short-history belief
  sets were checked against the Python enumerator.
- All 145 old decision-position counts matched in a historical native replay;
  aggregate observation processing fell from 479.648 to 3.343 seconds.
- Thirty-two new study games had no timeouts. The strict reference still had
  three explicit state-cap forfeits; all adaptive variants completed without
  resource/protocol forfeits.
- The direct five-second-ceiling match was one draw and one loss for adaptive
  Fogitos, so no superiority over the reconstruction is established.
- Linux CI independently built the native library and Stockfish and passed the
  extended suite at [`13b528f`](https://github.com/joshcliu/fog-of-war/actions/runs/39461236254).
  The final budget-control regression also passed locally.
- See the [full experiment report](native-and-clock-study-2026-10-20.md) for
  exact configurations, retention tradeoffs, provenance and limitations.

## Optional checkpoint recovery and terminal-check optimization

October 20, 2026. Code commit `b2818d6`.

- [Linux CI passed](https://github.com/joshcliu/fog-of-war/actions/runs/39467947455),
  including the native library and Stockfish builds, 13 upstream tests and all
  41 project tests. New checks cover checkpoint protocol phases, transactional
  failed recovery, replay of moves and observations, and resumed search after
  a previously depleted turn.
- Local `make check` passed before the final terminal optimization; all affected
  reference/research tests and the new recovery integration test passed after it.
  The original submission ZIP remains byte-identical.
- Fixed-round profiling of eight decisions produced identical strategies,
  expansion/iteration counts, root counts and evaluator calls before and after
  the early-exit terminal test.
- Thirty-six tracker runs per configuration on twelve shared histories reduced
  unresolved depletion from 16 to 9 with optional checkpoint recovery. This
  measures consistency survival, not accuracy of hidden-board probabilities.
- See the [checkpoint study](checkpoint-recovery-2026-10-20.md) for fresh games,
  memory/clock limitations, complete experimental data and the C++ port assessment.
