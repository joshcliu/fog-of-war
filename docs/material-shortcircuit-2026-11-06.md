# Material-guard safe-move shortcut

## Completed result, November 6 at 19:02 UTC

**9/24 (7 wins, 4 draws, 13 losses)**, no forfeits or technical failures.
The independent terminal review passed all 24 games, 1,070 pins and 20 corruption
controls, including private observations, clocks, exact commands and runtime
hashes. The candidate failed its 15/24 advancement gate; no Linux integration,
combination, confirmation or promotion follows.

Candidate/parent totals were 110/331 seconds in material checks, 95/49 turns with
incomplete optional guards, and 1/5 emergency decisions. These are different
game trajectories, not causal timing comparisons. Faster checks and fewer
emergencies did not yield a passing strength screen. Full evidence:
`results/macos-material-shortcircuit-terminal-review-2026-11-06-v1/audit.json`.
Historical partial observations below remain dated intermediate evidence.

Current full-game status at 18:44 UTC: **6.5/18**, zero technical failures.
The candidate cannot reach its registered 15/24 advancement threshold, even if
it wins every remaining game. Finish all 24 and the independent terminal audit;
do not integrate or promote based on the earlier mechanism result.

The CPU diagnostic showed that material checking can consume most of the final
defensive-check allowance. Source inspection found an avoidable part: the guard
evaluates value-comparable alternatives before asking whether its proposed move
already has zero sampled king risk and passes the unchanged material veto.

The opt-in patch evaluates that move first. It returns early only when its sampled
king risk is exactly zero, it passes the material check, and the hard king-risk
threshold is positive. No alternative can strictly improve a zero king-risk
score; the original completed guard would then retain this move. Otherwise, the
original alternative scan continues with its existing per-call risk cache.
Samples, thresholds, risk calculations, evaluator and beliefs remain unchanged.
This is an instance-local override, disabled by default.

This differs from the failed lazy-material experiment, which deferred exchange
calculations while still comparing alternatives. Its 11.5/24 result remains a
negative result. The catastrophe shortcut is absent from both arms here; its
ongoing Linux screen is unchanged.

## Completed mechanism diagnostic

[Protocol](../benchmarks/plans/macos-material-shortcircuit-2026-11-06-v1.json),
output `results/macos-material-shortcircuit-2026-11-06-v1`.
All 11 predeclared historical private pools were used, with their recorded chosen
action and minimum/maximum modeled king-risk actions, deduplicated. Eight
color-reflected synthetic cases exercise dangerous actions. Action values are
controlled fixtures, not reconstructed production values.

- All 35 completed comparisons preserved the move, deterministic sample and RNG.
  Seventeen comparisons redirected an unsafe input, so the check also covers
  branches that must continue evaluating alternatives.
- Aggregate exchange-evaluation calls on private inputs were 44.19% of the
  parent's; aggregate median guard time was 48.64% of the parent's.
- Across 33 deadline pairs, seven additional checks completed, with no reverse
  cases. All eight injected cancellation and 32 threshold/mode checks passed.
- The metadata review confirmed completed process status, unchanged 1,050 pins,
  and recomputed work/completion counts. No games were played.

These reused historical fixtures establish a mechanism, not unseen strength or
the cause of the arena losses.

## Full controller and ordinary-history safety

[Controller protocol](../benchmarks/plans/macos-material-shortcircuit-integration-2026-11-06-v1.json)
completed all 15 processes. Two fresh seeds preserved parent/default-off/on
fixed-work fingerprints, including policies, values, roots, moves and RNG.
Four private contexts at normal and low clocks passed paired full-turn checks.
No Stockfish fallback, restart or hard kill occurred. Every decision preserved
private legality, current endpoints, normalized policy and the mandatory king
scan; optional cancellation remained atomic.

For example, the white-idle context's material check fell from 0.252 to 0.015
seconds, and its whole decision from 0.711 to 0.466 seconds. This single matched
diagnostic is not a general speed or strength estimate. The native runtime is
the frozen Mac Idle Budget parent, not the combined Linux release.

The [eight capped wire games](../benchmarks/plans/macos-material-shortcircuit-wire-2026-11-06-v1.json)
are dispatched with fresh balanced-color seeds, ordinary private-history updates
and no diagnostic re-rooting. Their score is descriptive only. All startup,
clock, private-input, guard and resource checks must pass before a separately
registered exact-release Linux experiment. No defaults or arena package changed.

## Related loss inspection

The first completed loss in the separate Mac screen, seed 72230102 Black,
illustrates why material accounting must include replies. The queen loss after
`...Qb6 Qxb6` was followed immediately by `...Nxb6`: it was a queen exchange,
not an unreciprocated nine-point blunder. Later, at private endpoint 69,
`...Rxb1` captured a visible bishop, but White's king on c2 was hidden in Black's
view and answered `Kxb1`. Both optional guards completed, with 38,251 current
worlds and no emergency decision. The independent king scan concerned our own
king, not the rook's survival. This is a concrete hidden-defender exchange loss,
not evidence of a timeout. The saved trace alone does not establish how often
the material guard's sample contained the king, nor which alternative was best.
The experiment is unchanged while its full cohort runs.

Source inspection further limits that example: the guard values a bishop at
330 centipawns and a rook at 500. Losing the rook after capturing the bishop
is a net 170-centipawn loss, below its unchanged 300-centipawn catastrophe
threshold. Even a sample containing the hidden defender need not veto it.
This exchange therefore does not establish a missing-belief bug. Ordinary
exchange losses are meant to be priced by search; these guards are backstops.

The first 11 completed games scored 5 points, with no technical failures.
Material-check totals were 60.3 seconds over 498 candidate decisions versus
185.3 seconds over 499 parent decisions, but incomplete optional checks were
36 versus 35. These totals come from different game trajectories. They show
why reduced checking time cannot be equated with better play. Of the first
five candidate losses, one ended in emergency play, two had incomplete final
optional checks, and two had completed checks. In game 72230103 Black, the
selected king escape was the only action below 100% modeled immediate danger.
The final failure cannot simply be labeled a missed safe alternative.
The fixed prefix and source interpretations are recorded in
`results/macos-material-shortcircuit-screen-2026-11-06-v1/partial-11-game-inspection-2026-11-06.json`.

An independent full-cohort reviewer is now implemented and registered in
`benchmarks/plans/macos-material-shortcircuit-terminal-review-2026-11-06-v1.json`.
It reconstructs outcomes and private views, checks every attempt, clock, command,
source/runtime identity and saved audit, and challenges both-color records with
20 corruptions. It runs only after all 24 games finish and release compute.
Its syntax has been parsed; execution and a passing review remain pending.

The Linux catastrophe-only candidate lost game 71470110 Black after 98 plies,
without a technical failure. At its final decision, it retained 262,144 boards
with partial coverage. The independent king scan completed: every move had
nonzero modeled risk (30.7% to 100%), while both optional guards ran out of time.
The chosen `h6g7` had 40.8% sampled risk; `h6h7` had 30.7% under that sample.
The preceding decision completed both optional guards and still faced danger.
This is evidence of several limitations, not proof that this new shortcut would
save the game: its safe-move early exit would not apply to a positive-risk move.
Replay and both private metric streams remain under
`results/sketch5-catastrophe-shortcircuit-2026-11-06-v1/screen-71470110-black/game/`.

A metadata-only scan of the first 22 completed screen games found four candidate
decisions, across two losses, where the independent king scan was complete,
optional guards were incomplete, no value-comparable move had zero sampled
risk, and a lower-positive-risk alternative existed. The existing final guard
requires an exactly zero-risk alternative, so it cannot intervene there. This
was four of 1,063 candidate decisions, not a broad explanation of the cohort.
The saved table is `partial-positive-risk-metadata-2026-11-06.json` within the
Linux result directory. No alternative move was played or evaluated using truth.

The [separate Mac full-game protocol](../benchmarks/plans/macos-material-shortcircuit-screen-2026-11-06-v1.json)
is registered for 24 fresh balanced-color 180+2 games against its unchanged Mac
parent, conditional on all eight wire safety games passing. It changes only the
material shortcut; it does not combine it with the catastrophe shortcut. A clean
15/24 permits prioritizing independent Linux validation, not promotion or
completion of the Linux/five-opponent goal. All eight safety games passed, including large live beliefs, both colors, private histories and cancellation contracts. A metadata review verified the complete attempt ledger and unchanged 1,068 input pins. The 24-game screen is now dispatched as `macos-material-shortcircuit-screen-2026-11-06-v1`; no screen result is claimed yet.
