# Persistent UCI cancellation (V5)

Isolated successor of V4. A normal turn deadline sends `stop` to the warm
Stockfish process instead of killing it. An unfinished evaluation is discarded;
its remaining output through `bestmove` is drained before any new command.
The drain is charged to the next request, with a50mscap. True operation stalls
and failed stop writes still kill the process. No cancelled leaf enters a cache.

Native belief, search, evaluator depth1, guards and all budgets are unchanged.
Telemetry records stops/drains/restarts/hard kills. Default execution still
delegates to the original bridge unless `--bounded` is supplied.

Tests cover stale response isolation with a controlled fake engine, pending
response deferral, true stalls,8real Stockfish stop/reuse cycles (depth30only
in diagnostic stress, then depth1), and matched sequential private histories.
No source changes are made to frozen V4. Its two late budget failures remain
unresolved, and new safety/timing gates must pass before any strength games.
