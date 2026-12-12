# All-game resolving experiment

The only candidate change is the pinned v1.6 profile's
`gadget_opening_plies=14` becoming `0` (upstream's all-game setting). Native
allocator, belief handling, 32 search roots, evaluator, book, guards, budgets and
resources stay fixed. No structural carryover or learned posterior is added.

The private probe records the actual `resolve_gadget` argument at the solver
boundary in both arms. Recorded own moves advance each historical stream; the
probe's counterfactual choices never alter its input history. Early-turn
fixed-work probes must match exactly. Later decisions may differ, but that is
diagnostic evidence, not a win-rate measurement. Timed paired decisions may also
differ because of scheduling and the amount of work completed. A changed move
alone is not evidence that the new objective improved its quality; actual phase
traces establish activation, while fresh games would measure strength.

The allocator parent completed 11/24 points with clean audits. The registered
diagnostic then passed two fixed-work parity groups and all 96 private decisions
per arm: zero emergencies or overruns, 68 actual post-opening resolving calls in
the enabled arm, and 27 changed later choices. That establishes validity, not
strength. See `docs/misty-system-allocator-review-2026-11-02.md`.

The separate games runner requires the frozen diagnostic gate before eight
short-clock safety games and 24 fresh balanced-color games against frozen Linux
Adaptive. It records the user's new goal of at least 20/24 points separately
from the historical 15-point advancement rule. It cannot launch confirmation or
promote a default. Any failure stops for review; a complete negative screen is
not rerun with another seed range. Further research requires a new hypothesis.

`adapter.py --resolve-throughout` selects the experiment. Without the flag it
executes the unchanged system-allocator parent. The native artifact, configuration
helper, game adapter and runner are separately hashed by the game protocol.
