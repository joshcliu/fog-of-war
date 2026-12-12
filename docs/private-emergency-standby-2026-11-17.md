# A playable move before belief work starts

Build a separate Fogitos v5 research controller that prepares one private-view move before advancing the belief. Keep the 180+2 clock controller, native library, search, book and guards. Use the saved emergency move on a zero-board turn, on expiration without a valid search decision, and on the known invalid-tree exception. A completed search or saved valid search decision takes precedence.

Use the existing private emergency scorer. In order it looks for a visible royal capture, avoids provable king exposure, considers uncertain visible slider rays, then scores material, development and recent repetitions. Randomize equal best scores using the game seed, side and ply independently of search. Prepare a uniformly random legal move first in case there is too little time to finish ranking. Charge preparation to the same turn, with a maximum of 20 ms or 2% of the allowance, whichever is smaller. A negative or negligible budget uses the ready random move.

## Development check

Use every source-confirmed emergency in the existing November 15 archived comparison. Exclude its one explicitly hypothetical move. Compare the recorded choice, the exact uniform expectation over all legal moves and the candidate at seed 117631901. Use only private inputs to choose. Measure immediate losses on the actual board afterward using the official referee and repetition history. Report new immediate losses as well as avoided ones, timing and deadlines. This archive has already been studied and repeated turns from one game are correlated. This check makes no strength or promotion decision. No games or changes to the arena package are part of this check.

    .venv/bin/python benchmarks/compute_slot.py --label standby-build -- .venv/bin/python -m benchmarks.emergency_standby.build .build/emergency-standby-v1

The resulting directory can run through its normal Linux `run.sh` entry point. On a machine with Misty's Python dependencies, make the frozen engine source importable for the replay and run `python -m benchmarks.emergency_standby.replay OUTPUT.json` under the compute slot.

## Recorded decisions

All 123 source-confirmed turns from 20 games qualified. The following counts measure immediate referee losses after replacing one recorded action. The uniform column sums the fraction of legal moves that lose at each origin, so it integrates over every possible draw.

| Origin | Turns | Played alphabetical | Uniform legal, expected | Prepared private move |
|---|---:|---:|---:|---:|
| Arena | 10 | 2 | 2.09 | 1 |
| Sketch5 | 113 | 12 | 13.93 | 8 |

The policy avoided five immediate losses and introduced zero on this archive at the fixed seed. Six decisions had tied best scores. Every ranking completed, with maximum elapsed 6.40 ms locally. At ply 52 of arena game 8nuyq4pi, 29 of 31 legal moves immediately lost. The standby chose Rh1xg1. The earlier material-aware policy already avoided the same five losses in this cohort. These data support having a tactical backup and do not isolate a benefit from random tie-breaking. [Replay audit](../results/local-private-standby-2026-11-17-v1/replay.json)

The Mac controller check used the candidate's packaged Python, a compatible Mac native build, and a stub for Linux process memory telemetry. The opening took the search path. A forced zero-work update on the recorded rook position returned Rh1xg1 through the emergency path and recorded it as the next own move. Thirty-two expired-budget seeds produced legal alternatives and reproduced the same choice at the same seed. The first smoke invocation used an older Mac extension lacking the seed-once interface and exited before its first move. The replay initially used a Python environment missing NumPy and exited before reading positions. Subsequent checks used the local Misty environment. A Linux launch and fresh full-game comparison remain open. [Controller fixture](../results/local-private-standby-2026-11-17-v1/controller.json)
