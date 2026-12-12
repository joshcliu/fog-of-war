# What Fogitos can still know when its sampled boards run out

The released v5 controller can have zero boards consistent with its latest observation. Its emergency rule then takes the first legal move in UCI order. This experiment gives the controller a second way to remember the game. For each square it records which enemy piece types could occupy it and whether it could be free of enemy pieces. It knows all its own pieces. After an opponent turn it considers one move at a time, applies the next private observation to that hypothesis, and merges the surviving possibilities. Each turn can rule out a threatened square even after all sampled full boards have disappeared. The representation loses correlations between squares, so some impossible layouts also survive. It supplies neither a probability distribution nor a replacement set of search roots. [Tracker](../benchmarks/symbolic_history/domains.cpp) · [Design and gates](../benchmarks/symbolic_history/design.json)

The policy asks which of its legal moves can leave its king immediately capturable. If the tactical fallback's favorite is uncertain and a demonstrably safe alternative exists, it takes the best-ranked safe move. Ordinary search, retained completed moves, and the visible king capture keep their priority. The tracker reads only its own moves and its sequence of private observations. The independent referee supplies the labels after the choices have been saved. [Policy](../benchmarks/symbolic_history/policy.py) · [Action comparison design](../benchmarks/symbolic_history/policy_design.json)

## Can it identify safety reliably?

After development on 122 games, we checked 48 separate v5 games. The true contents stayed within the permitted square contents on all 4,400 views. Of 67,851 offered moves, the latest view alone certified 34,248 safe from immediate king exposure. History certified 46,167, with zero false safe or false fatal classifications. History provided a newly certified alternative on 11 of 18 emergency decisions across five games. The 99th-percentile native update on Mac took 0.048 milliseconds. This timing covers updating the tracker and excludes ranking the legal moves. We separately checked both players' views for en passant, both castles and all four promotion choices over 1,646 legal actions. [Held-out audit](../results/local-symbolic-single-mover-2026-11-18-v1/test.json) · [Special moves](../results/local-symbolic-standby-2026-11-18-v1/special-moves.json)

## Does it change the chosen move?

Each cell below counts moves after which the referee immediately awards the opponent the game. Each selector faced the same private positions. A zero here measures survival of a single move.

| Archived emergency decisions | Actually played by v5 | Tactical fallback | Tactical + current sight | Tactical + history |
|---|---:|---:|---:|---:|
| 123 from older Linux and arena games, previously studied | 14 | 9 | 8 | 8 |
| 18 in the 48 held-out games | 3 | 2 | 1 | 0 |
| 51 from 102 additional Linux games | 1 | 1 | 0 | 0 |

On ply 55 of game 386713111 as Black, a hidden White bishop on c4 attacked g8 along d5–e6–f7. Moving either pawn from f6 or g7 left the king on g8. Seeing the current squares alone gave Black no certified escape. Its observation history certified Kh8. The real board verified the escape, and the real controller returned Kh8 in the forced-empty integration fixture. All four modes also produced the same searched move in a fixed-work opening check. On Mac, the fixture used a compatible native engine and substituted the Linux process-memory reading. [Replay](../results/sketch5-tactical-frontier-2026-11-16-rc1/release/release-population-misty-opening-386713111-black/game/replay.json) · [Controller trace](../results/local-symbolic-standby-2026-11-18-v1/controller-history.json) · [First two panels](../results/local-symbolic-standby-2026-11-18-v1/review.json) · [Third panel](../results/local-symbolic-standby-origins-2026-11-18-v1/one-ply-review.json)

## Why we stopped before terminal matches

We named 148 potential source games for fresh matched continuations, excluded 46 overlapping games, and inspected all 51 logged emergencies in the remaining 102 games. History changed 13 choices against plain tactics and only one against sight alone. Including either kind of disagreement yielded 14 observations. Taking the earliest per original seed and one per eight-ply opening left three independent cases, one White and two Black. Six with both colors represented were required. Zero continuations launched. An extra defensive resource exists, but its incremental effect on this population was rare. General playing strength remains unmeasured. [Enrollment rule](../benchmarks/symbolic_history/returns_design.json) · [Enrollment](../results/local-symbolic-standby-origins-2026-11-18-v1/enrollment.json)

The controller is available as a separate host-built research variant. To build on Linux from the repository root, run the command below and select a mode using the environment variable. Use Python 3.14 and the repository's normal Linux v5 runtime to play. The default mode is off. The other modes are plain, sight, and history. On Sketch5 we verified all package file hashes and rebuilt the native library. The unmodified frozen controller and disabled derivative agreed in a normal searched decision and in the forced emergency. All five controller runs and both isolated Linux entry-point checks (ordinary and history modes, 180+2) passed. This is a functional qualification. [Linux receipts](../results/sketch5-symbolic-standby-qualification-2026-11-18-v1/review.json)

```sh
python3 benchmarks/compute_slot.py --label symbolic-standby-build -- python3 -m benchmarks.symbolic_history.build .build/symbolic-standby-v1
FOGITOS_SYMBOLIC_STANDBY=history .build/symbolic-standby-v1/run.sh
```
