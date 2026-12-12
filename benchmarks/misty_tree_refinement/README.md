# Continue solving a full tree — diagnostic passed; safety study stopped

This is the registered follow-up to the completed resolving experiment. The only policy change is to stop expanding once the existing
8,192-node ceiling cannot accommodate the existing 256-node reservation, while
continuing equilibrium passes within the same turn deadline. The original
allocation guard remains intact. No cap, root count, evaluator or clock increase.

In the completed system-allocator screen, 428/950 searched decisions returned
more than 0.5 seconds before their whole-turn allowance. Every one had at least
6,500 nodes in its last completed snapshot; median 7,722. Together they left
1,152.65 seconds of nominal allowance unused. Banked time is not automatically
wasted time, and these correlations do not prove the exact stop cause. The
source identifies a plausible mechanism: `EqProxy` raises `BudgetExpired` at
capacity, and `bounded_solve` returns its last snapshot, ending the whole solve.

`patch.py` is disabled by default and only operates on an isolated frozen source
copy. Its native-loop hook runs before expansion selection, so once growth is
frozen it performs no further expansion RNG draws or leaf work. Equilibrium
updates, checkpoints, memory guards and deadline checks continue unchanged.
This can improve policy convergence but cannot add tactical depth. More
iterations on inaccurate leaf values can also worsen decisions.

The registered diagnostic fixes all-game resolving as its parent and uses fresh seeds.
Required evidence:

- Explicitly capture the baseline capacity exception; do not infer it solely
  from a near-full snapshot or a short decision.
- Exact default-off and below-cap fixed-work parity, including policy, RNG,
  roots and risk output.
- Authentic paired private histories with actual freeze telemetry; node count
  must remain constant after freeze while complete equilibrium iterations grow.
- Same input histories and clocks, legal current moves, no extra emergencies,
  bounded memory and clean elapsed-time checks.
- Verify that time-limited interruption still returns a completed policy and
  that the original native allocation backstop remains enabled.

Only after a passed diagnostic and the active cohort's completed review should
a new eight-game safety gate and 24-game strength protocol be registered. No
strength seeds are selected yet. The target remains at least
20/24 points; a larger iteration count does not satisfy it.

## Prepared implementation

`build.py` copies the frozen Python package into a separate overlay and patches
only `fow_bounded.py` and the native-tree loop in `gt_cfr.py`. It reuses the exact
frozen Rust extension and Stockfish executable. `configuration.py` verifies
module origins, allocator identity and explicit activation; it cannot configure
an already imported engine. `trace.py` records actual capacity exceptions and
completed policy snapshots without reading referee boards.

The diagnostic runner exercises two fixed-work parity groups, two real native
capacity cases, two forced-deadline retention cases and four paired authentic
private histories. Its plan is
`benchmarks/plans/sketch5-misty-tree-refinement-diagnostic-2026-11-02-v2.json`.
The parent screen finished at 18.5/24 and passed an independent completion audit.
The plan is now registered with that parent; the runner refuses draft plans and
requires the completed audit. Remote validation is the next step. No strength
games have run for this change.
Diagnostic seeds are reserved independently; strength seeds remain unallocated.

V1 dispatch failed before any bot tests: its client-generated completion audit was
under an excluded server-owned output path. V2 keeps the audit byte-identical in
a separate analysis-input folder, with fresh seeds and a new output directory.
The candidate and validation gates are unchanged.

## Completed diagnostic and fresh games

V2 passed two fixed-work parity groups, two capacity cases (224 control iterations
versus 1,024 enabled, constant post-freeze node count), and two controlled deadline
cases that retained the last completed policy. All four recorded private histories
passed, with 96 decisions per arm, no emergencies or positive timing overruns,
17 control capacity stops and zero enabled capacity stops. This is mechanism
evidence, not a playing-strength result.

The separate game protocol is
`benchmarks/plans/sketch5-misty-tree-refinement-games-2026-11-02-v1.json`.
It preserves the exact tested overlay and native runtime, adds an explicit
production adapter, and requires eight clean safety games before 24 fresh games
against frozen Linux Adaptive. `adapter.py` configures the overlay before any
engine import; without `--tree-refinement` it delegates to the frozen parent.
The registered parent is all-game resolving. No defaults change.

The strength runner subsequently stopped after two clean safety wins and one
frozen-opponent startup forfeit. No normal-clock screen games ran. A separate
unchanged-incumbent startup diagnostic reproduced the timeout in 1/12 launches.
See `docs/misty-tree-refinement-review-2026-11-02.md`; no automatic retry or
promotion is authorized by these results.
