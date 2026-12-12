# Batched belief continuations — November 1, 2026

Status: isolated remote build passed in 42 seconds; `sketch5-misty-batched-v3`
(PID 1324597) was confirmed live at 20:37 UTC in the frozen-V2 matched diagnostic.
Candidate mechanism results and all games remain pending.

The user authorized continued research toward a verified stronger general
tournament bot. V2's recent/oldest scheduler improved a difficult history, but
introduced four misses in an unpruned backlog and examined about half as many
transitions per equal-budget update in the hard sections. Those observations
motivate amortizing move generation and queue maintenance, not increasing time.

V3 generates one parent's move list once and processes at most 32 successors
before returning to the scheduler. Time checks remain inside the batch. The first
unexamined offset survives cancellation. The recent/oldest ratio stays seven to
one, now measured in bounded quanta. A reserved active-parent slot keeps total
pending work within 262,144; this can change pruning choices at capacity and is
recorded as a limitation. Search, evaluation, 32 roots and whole-turn budgets
stay fixed. No recovery module or model is added.

The new protocol compares frozen V2 and V3 with seed 1150101 and equal one-second
belief-update budgets. The original 12 histories, V2's additional six fixtures,
and six newly reserved 1021205–1021207 perspectives stay in separate groups.
Each group needs at least 95% current support; extra easy histories cannot dilute
a failure. V3 must reduce combined missing checkpoints in 97103 Black and
97105 Black by at least one and avoid an aggregate regression. The tests also
check exact small supports, single-step and queued-update interruption, batch
bounds, stale snapshots, memory, time, fixed-work solver parity, and 32 startups.
Historical histories remain diagnostic evidence, not independent strength scores.

Only after those gates may the runner execute eight safety games, a 24-game
180+2 screen, and conditional 100-game confirmation against frozen Linux Adaptive.
The unchanged score, forfeit and confidence requirements remain in force. A
confirmation success still needs separately registered replication and opponents.

Protocol: `benchmarks/plans/sketch5-misty-batched-2026-11-01-v3.json`.
Runner: `benchmarks/run_misty_batched_study.py`.
Job: `sketch5-misty-batched-v3`.
Output: `results/sketch5-misty-batched-2026-11-01-v3`.

Both scheduled automations stay paused. The active goal can continue the research
without restarting either automation. Old artifacts, source snapshots and failed
gates remain preserved. No default changes, arena uploads or external publishing.

## Completion review

V3 passed mechanism gates: 387/393 development, 200/200 prior validation, and 194/199 new validation checkpoints had current support. Frozen V2 had 767/792 overall versus V3 781/792. This is diagnostic evidence only.

The first short-clock safety game (1151101 Black) lost by king capture after 36 plies. No forfeit occurred, but 13 internal turn-budget violations stopped the study. All 18 candidate decisions had current compatible boards; 17 became emergency moves. The Python material and catastrophe commit guards lack internal deadline checks; a post-guard check discards the searched move after an overrun. No normal-clock strength or confirmation games ran. The failed game and all source/build hashes remain preserved.
