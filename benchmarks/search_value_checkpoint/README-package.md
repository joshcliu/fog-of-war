# Fogitos Search and Value RC1

This experimental Fog of War chess player combines the Opponent Slip Search RC1 solver and the Learned Search Value RC1 evaluator. Both are descendants of Fogitos v5, the local name for the release deployed as arena v4.

During search, the simulated opponent places one eighth of its probability on uniformly represented replies and seven eighths on its strategic policy. At ordinary Stockfish-scored child positions, a learned model applies a bounded correction fitted to Fog of War game outcomes. Sampled private boards, king-safety checks and the clock follow the v5 release. The package manifest records both component hashes and the common release hash.

On Linux x86-64 with CPython 3.14, extract this archive preserving Unix file permissions and run `./run.sh` under a referee that speaks the MIT Fog of War bot protocol. Dependencies, weights and Stockfish are included. The launcher accepts `--seed INTEGER` and `--metrics PATH`. Standard input and output carry game messages. Diagnostic records include `opponentSlip.changedSetVisits` and `learnedLeaves.changedChildren`.

The engine and dependency licenses are included in this archive. See `NOTICES.md`.
