# Exact native exchange diagnostic

## Terminal result and retrospective loss inspection

The full Mac screen finished **10.5/24 (8 wins, 5 draws, 11 losses)**, below
the preregistered 15-point advancement threshold. There were zero forfeits or
technical failures. The independent terminal reviewer checked all 24 raw games
and rejected all 24 corrupted-record controls. The Linux portability work below
remains **unselected and undispatched**. Faster exact checks did not establish
stronger play.

The read-only [loss inventory](../results/native-exchange-loss-inspection-2026-11-06/inventory.json)
checks the archived hashes against the completed independent audit and covers
every candidate loss. It runs no engine, referee, or new simulation:

- None of the 11 losses used an emergency decision, even earlier in the game.
- At each final decision, the completed independent king scan found positive
  immediate-capture risk for every available action in its retained sample.
- In 10 losses the selected final move had minimum sampled king risk. In 10,
  both optional checks also completed. In 10, the candidate was already behind
  in material before its final decision.
- White scored 8/12 and Black 2.5/12. This descriptive split does not identify
  an opening or color bug, and is not a reason to select a subset of results.

The risk tuple is `[boards used, dangerous boards]`; a zero numerator is retained
as a zero-risk action. These fractions are conditional on the sampled support,
not calibrated probabilities. No zero-risk sampled action does not prove the
true position was unsavable. Referee material counts (pawn 1, minor 3, rook 5,
queen 9) are post-decision audit information only.

Two development examples move the investigation earlier than the final loss:

| Private decision | Retained evidence before the move | Recorded continuation |
| --- | --- | --- |
| `screen-72340109-white`, ply 100, `Kd3-d2` | All 8 search roots contained black pawns on f3 and f4; the chosen move had zero immediate king risk. | At ply 102, 8/22 roots already placed the pawn on f2. White played h3-h4 and Black promoted on f1. |
| `screen-72340112-white`, ply 112, `Rb1-a1` | All 32 roots contained the g2 pawn and 13 contained the h3 pawn. The independent king scan assigned zero immediate risk to the rook move. | Black played h3-h2. At the next decision all actions had positive sampled risk; White chose the minimum-risk Kh2 and lost. |

These threats were represented in search roots; neither example is explained
by an empty belief alone. They motivate checking whether the search recognizes
promotion and threats that develop over several moves. They do **not** show
that a different available move would have saved either game. Six private-only
development contexts were exported with hashes in the inventory: recorded own
observations, own moves and sampled roots, without referee boards or opponent
moves. They require separately registered compatibility and replay checks before
any diagnostic execution, and can never become held-out strength evidence.

For comparison, inspection also covered the earliest White win and the sole
Black win, selected by that rule rather than an unusually attractive tactic.
In `screen-72340102-white`, the last four own decisions had 26, 2, 1 and 1
current worlds. White used its queen and rook to finish the attack, playing
Qd7-c8 and Rd1-d8; Black's next move made its king capturable. In
`screen-72340109-black`, the last four decisions had 35, 6, 1 and 4 worlds.
Black advanced f4-f3 and moved its rook e3-c3-c2 before White stepped into a
capturable position. Both games used search throughout, and both optional
checks completed on every one of these final decisions. Their samples assigned
zero immediate own-king risk to the chosen moves. The private observations and
recorded moves support conversion with a small retained belief; they do not
show the speedup caused the wins. The inventory's source hashes cover these
raw records as well as the losses.

This screen used the older Mac Idle Budget parent, before the combined
correctness repairs. The next question is whether the current combined parent
still mishandles these private contexts, and whether the ongoing expansion
statistics repair changes that behavior. The two live strength cohorts continue
unchanged; no additional local engine work runs alongside their timed games.

Evidence: [independent terminal audit](../results/macos-native-exchange-screen-review-2026-11-06-v1/audit.json),
[inventory source](../benchmarks/misty_native_exchange/ending_inventory.py).

## Conditional Linux portability preparation

The separate Linux portability runner is implemented in
`benchmarks/misty_native_exchange/linux_portability.py`; its protocol is
`benchmarks/plans/sketch5-native-exchange-portability-2026-11-06-v1.json`.
It is **draft, untested and undispatched**. Syntax inspection is not a runtime
check. It requires the complete Mac screen to reach 15/24 with no failures and
an independent terminal audit, plus separately locked admission contracts.
The terminal result hashes must be added before registration. No partial score
permits dispatch, and no source upload is allowed while the Linux roster owns
the source lock.

The runner builds the unchanged C++ source as a new ELF shared library, copies
the frozen EP-repaired Linux release into an isolated directory, and reuses all
scalar, 18-context guard and 35-case broad-support checks. It preserves compiler,
source, runtime and generated artifact hashes, uses sequential host admission
and the compute lock, and launches no games or Stockfish process. Even a pass
requires separate Linux controller/default-off and ordinary-history safety
checks before a fresh strength protocol. It includes neither shortcut.

The original 17 admission checks are preserved in
`benchmarks/misty_native_exchange/linux_portability_contracts.py`. Source review
found that the draft pinned the installation manifest but did not verify its
listed installed files. The runner now verifies those files and records the
actual Python and loaded frozen-module paths and hashes. An explicit benchmark
import path also removes reliance on the caller's Python path.

The unexecuted V1 admission protocol is superseded by
`benchmarks/plans/macos-native-exchange-portability-admission-2026-11-06-v2.json`.
Its runner adds five metadata checks: a valid runtime, changed or missing
dependencies, a wrong interpreter and a module loaded outside the isolated
release. Together with the original admission checks, this is 22 checks.
They have not executed; they wait for the existing screen and independent
review. Static parsing is not verification of Linux execution or the inherited
compute lock. No active candidate, active source pin, threshold, or default changed.

## Completed Mac diagnostic stages

Update 19:33 UTC: **all eight safety games and the independent audit passed**.
The audit reconstructed every replay/private view, verified all 1,086 pinned
source/runtime inputs, commands, clocks and the native library, and rejected
24 corrupted-record controls. No forfeits or native calculation errors occurred.
The registered full 24-game Mac screen is now running; its schedule/accounting
contracts passed before the first game. No strength score is available yet.

Across capped safety games, candidate/parent optional-check interruptions were
13/61 and emergency decisions 13/32. The candidate's 13 emergencies all occurred
in one 30+1 game with unfinished, capped enumeration and zero idle recovery slices;
normal-clock safety had none. The fixed one-second search reserve leaves no extra
recovery time after the initial belief slice at those short clocks. This repeats
a known limitation, not evidence of an exhaustively contradictory full belief.
These totals span different trajectories and do not establish playing strength.
The separate normal-clock screen leaves timing, recovery and thresholds fixed.


Status at 19:19 UTC: the scalar, broad-support and full-controller stages
**passed**. Eight fresh capped games with ordinary private history are running
locally. The Linux five-opponent cohort is unchanged. No strength improvement is
yet established.

The initial diagnostic checked **308,952 exact scalar results** and all 18
complete two-guard decisions. Guard time was 27.1% of the parent; 34 additional
deadline comparisons completed, with zero reverse cases. Invalid inputs and
cancellation controls passed.

The separate broad-support protocol tested all 35 preregistered cases, including
1,000-world pools. Complete decisions, sampling and RNG matched the parent;
time was 35.9% of the parent, with six additional deadline completions and zero
reverse cases. The full-controller protocol then passed all 15 processes, exact
fixed-work parity for two fresh seeds, legal moves at normal and low clocks,
and zero native errors or Stockfish failures. Completed metadata reviews verified
all pinned source/runtime bytes and raw outcomes. These are mechanism and
integration results on development contexts, not tournament results.

The instance-local controller is disabled by default and replaces only the two
guards' exchange function. No samples, risk thresholds, search, time budgets,
promotion semantics or emergency policy change. The eight safety games use fresh
72330101/2 and 72331101/2 seeds, both colors, 30+1 and 180+2 clocks, capped at 80
and 60 plies respectively. They never re-root the private history. Native error,
wire, clock or provenance failure stops the study without rerolls. The protocol
is `benchmarks/plans/macos-native-exchange-wire-2026-11-06-v1.json`.

The next bounded hypothesis concerns the cost of the existing static-exchange
calculation. The safe-input shortcuts can skip unnecessary work when the proposed
move is already safe. They do not accelerate a genuinely unsafe input's exchange
calculation. Earlier memoization failed its speed and completion gates; that
negative result remains in `docs/misty-guard-attribution-2026-11-05.md`.

There is a concrete motivating loss in Linux game 71470105 White. At private
endpoint 38, White selected `Qxf2`, taking a rook. A hidden rook on f8 answered
`Rxf2`, leaving White down 400 centipawns on the exchange. The bot still retained
760 current boards with completed enumeration; two of its 32 search roots had
the f8 rook and clear intervening file. Its material guard expired after 126 ms,
and the following optional check had no time left. The independent king scan
completed, but it measures immediate king capture, not queen survival. Four
plies later all actions had certain king loss in the two remaining worlds.

This does not prove a completed material check would save the position: the
original material sample and the fraction meeting the veto are not recorded.
It distinguishes missing support from incomplete checks and search valuation.
The observation, root indices, telemetry, and source hashes are preserved in
`results/sketch5-catastrophe-shortcircuit-2026-11-06-v1/queen-exchange-loss-71470105-white-2026-11-06.json`.

The diagnostic adds an isolated C++17 library and Python binding under
`benchmarks/misty_native_exchange/`. It ports the frozen least-valuable-attacker
recurrence, including square tie order, material values, ignored pins and the
existing promotion behavior. It does not introduce a new chess heuristic. The
binding preserves the guard deadline and rejects partial native results. The separate
opt-in adapter now imports it; the frozen engine is not rebuilt.

The preregistered protocol is
`benchmarks/plans/macos-native-exchange-diagnostic-2026-11-06-v1.json`.
It requires exact scalar parity on nine mirrored fixtures, 256 deterministic
synthetic positions, and every root and pseudo-legal successor from all 18
previously exported private cases. It then compares both complete guards in
ABBA order, including moves, samples, RNG and evaluation counts; both arm orders
are tested at 5, 20 and 100 ms. Cancellation and invalid-input tests must pass.
The benefit gate requires total median time at most 80% of the Python parent
and at least four net additional complete deadline checks.

These are reused development inputs with at most 32 roots, not the original
1,000-world guard pools or fresh strength evidence. The later broad-support and full-controller stages address those integration
limits separately. Linux release validation and playing-strength tests still
require separate protocols; no automatic games or threshold changes follow
from the original diagnostic alone.

## Conditional strength evaluation registered before safety completion

The unchanged native candidate has a separate 24-game Mac screen registered at
`benchmarks/plans/macos-native-exchange-screen-2026-11-06-v1.json`, starting at
fresh paired seed 72340101, normal 180+2 clocks and a 1,000-ply cap. It cannot
launch until all eight safety games and their independent raw-record review
pass. All 24 games finish unless an infrastructure, clock or integrity failure
requires review. No score-based early stopping or rerolls. At least 15/24 clean
points qualifies further Linux validation; this local result cannot meet the
Linux goal. The independent terminal reviewer is also registered in advance.

## Residual deadline behavior observed during safety

In the first two closed normal-clock safety games, six candidate decisions still
had incomplete optional checks, despite zero native-call timeouts or errors.
The frozen controller reserves `min(0.15, 0.10 * allowance)` seconds after search;
its publication and guard margins leave about 130 ms at a five-second allowance.
Recorded cancellations used roughly 124–128 ms in the first guard, or exhausted
the remainder in the second guard. Completed search policies remained usable.
This identifies a residual allocation constraint, not a strength result or proof
that a larger reserve is beneficial. Timing remains fixed for the native screen.
Evidence: `results/macos-native-exchange-wire-2026-11-06-v1/residual-guard-budget-inspection.json`.
