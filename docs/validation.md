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
