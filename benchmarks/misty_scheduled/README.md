# Scheduled bounded Misty A2

Independent, opt-in revision of `misty_bounded` V1. The V1 source, build and
failed evidence stay unchanged. This directory copies the tested V1 scaffolding
so a future edit cannot silently change the historical implementation.

The change is in `cursor.rs`: each pending item stores a complete board, its
private-history event index, and the next unexamined move. Seven services favor
the greatest event index (FIFO among ties); every eighth serves the oldest item.
Retention uses the original seeded board priority independently of service order.
The pending cap includes partial parent and child continuations. Equivalent
states merge remaining move suffixes conservatively, which can repeat work.
Pruning still loses hypotheses; fairness only covers continuously retained work.

All world, time, search-root, evaluator and tree caps are unchanged. `runtime.py`
and the checked upstream builder transformations remain V1-identical. Without
`--bounded`, the adapter delegates to the original bridge. This is not a default.

Protocol: `../plans/sketch5-misty-scheduled-2026-11-01-v2.json`.
Runner: `../run_misty_scheduled_study.py --plan <that protocol>`.
Job: `sketch5-misty-scheduled-v2`, output:
`results/sketch5-misty-scheduled-2026-11-01-v2`.
Never rerun this job or reuse its seeds/output. All execution is on Sketch5,
under source and compute locks, with the registered two-core/8GiB limits.

`history_probe.py` runs a matched new-seed diagnostic using frozen V1 and A2,
each once. The twelve V1 histories are development data; six additional historical
streams are reserved for scheduling validation, not a blind strength estimate.
Both cohorts need at least95% current endpoint availability, improved availability
on97103Black, no aggregate regression, plus exact-support, scheduler, timing,
memory, solver/default-off and startup checks. Only then can8 safety games,
24 normal-clock games, and a conditional100-game confirmation run. The runner
stops on failed gates and does not promote, upload, push, or resume automations.
