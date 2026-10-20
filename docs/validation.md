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

The arena's exact Linux amd64 / Python 3.14.8 sandbox has not been exercised by
an upload. GitHub CI runs the same checks on Ubuntu/Python 3.14. Team access was
verified as **Fogitos**; the account had no submitted versions or rated games.
