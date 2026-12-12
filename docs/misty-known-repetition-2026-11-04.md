# Known repetition: passive diagnostic completed

The registered diagnostic completed at 14:56 UTC after the local screen and
independent terminal audit exited successfully. All 19 synthetic contracts
passed. The 20 development streams contained 1,089 queries and 88 exact position
witnesses. The detector certified the declared draw at White 2193105, ply112,
with earlier matching endpoints101 and105. The postgame audit found zero false
predictions or false witnesses. No policy was changed and no new game was played.
This validates the narrow mechanism on development data, not generalization or
playing strength. [Result](../results/macos-misty-known-repetition-diagnostic-2026-11-04-v1/postgame-audit/result.json).

The larger-search candidate's White 2193105 game ended in threefold repetition
after 113 plies. At private decision endpoints 100, 104 and 112 it had complete,
unpruned singleton beliefs. Its own bishop moves reached the same position each
time. The final selected move had a favorable displayed value despite producing
a draw. Every final safety check completed and neither bot used emergency play.
This is development evidence, not proof that another move would win.

The frozen search terminal logic checks king capture, while the referee also
tracks repetition. Stockfish receives the current FEN without historical moves.
See the [closed-game/source review](../results/misty-capacity-early-review-2026-11-04-v1/local-first-draw-repetition.json)
for private checkpoints, five matched source pins and 85 evidence hashes.
Eleven of the separate prior 72 Linux games were repetition draws; their
desirability or avoidability has not been established.

## Isolated implementation

[ExactHistory](../benchmarks/misty_repetition/knowledge.py) maintains a lower
bound on known past position occurrences. It accepts only a complete singleton
snapshot from a belief that began at the full public initial position and has
never truncated. An unfinished or retained singleton is insufficient. Once
support is lost, the diagnostic stops accepting new exact witnesses. Previously
established positions remain valid historical facts.

An exact current position and an actually played legal own move also establish
the following position. Each endpoint counts at most once; conflicting or stale
certificates are rejected. Repeated observations alone never establish a full
position. The key follows the course referee: piece placement, side to move,
cleaned castling rights and en-passant when FoW permits that capture. Historical
move counters do not distinguish repetition positions.

The module reports moves that provably produce a repetition draw with value
zero. It preserves the referee's higher-priority royal terminal condition.
It does **not** ban draws, compare displayed search values, choose a move,
modify a search tree, call Stockfish, or import into any running bot. A draw
may be the best available result. Future search integration would need to
represent the terminal value within the policy's actual objective.

## Registered diagnostic and execution boundary

The [protocol](../benchmarks/plans/macos-misty-known-repetition-diagnostic-2026-11-04-v1.json)
pins 928 files and fixes the first ten closed games of the current local screen,
covering both players' twenty private streams. All are development data, with
no holdout or strength claim. No histories may be substituted after a failure.

The [runner](../benchmarks/misty_repetition/study.py) requires the full local
24-game screen and its independent terminal audit to finish before acquiring
the compute slot. It is not queued while those workers are active. It runs
sequentially at nice 10 with the existing six-GiB RSS watchdog, no GPU, no native
build and no new bot decisions. Its total wall limit is 900 seconds.

Three stages are declared:

1. Nineteen synthetic contracts cover exact-history activation, endpoint
   deduplication, incomplete/pruned support, stale certificates, side, castling,
   FoW en-passant and royal-terminal precedence.
2. A separate process reads only stripped, sealed private inputs and saves its
   proposed draws and witnesses. It never opens a referee replay.
3. After predictions are sealed, the auditor reconstructs the recorded games
   and checks every witness and proposed draw against the referee. The declared
   development draw at White 2193105, ply 112, must activate, with zero false
   positives or integrity failures.

Implementation and tests are currently **unexecuted**. A passing result would
justify designing a separate opt-in search integration, not launching games or
claiming stronger play. Live overhead, behavior when a draw is preferable,
default-off parity, clock safety, fresh strength tests and Linux validation
would remain required. The timing cohort and larger-search screen remain
unchanged, as do every frozen artifact and default.
