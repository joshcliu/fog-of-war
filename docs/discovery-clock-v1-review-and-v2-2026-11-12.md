# Clock qualification V1 failed; unchanged controller gets corrected fixtures

V1 is terminal failed. All three exact postmortems reproduced the frozen policy
and reported value. Twelve clocked decisions completed at 3.902–3.907 seconds
under approximately 4.052-second allowances, with zero evaluator restart/hard
kill or emergency decision. Two contexts stopped at the prior-history setup
assertion; neither arm made a timed decision there. No game stage is authorized
by this failed qualification.

Independent artifact review verified 213 local input pins and 336 unchanged remote
hashes. The runner allocated eleven lanes although its protocol specified at most
eight: it passed the task count directly to the resource allocator. This resource
deviation is separately recorded and also makes V1 unqualified. All results and
failed inputs remain immutable.

## Why the unresolved Kxe2 was selected

All five dangerous roots assign the opponent's immediate knight capture probability
1 and the candidate utility -1. The threat is represented and correctly evaluated.
Resolve is fully active (`pMax=1`), so the Maxmargin component has zero mixture
weight. Each dangerous root contributes entry weight .025, against total active
root mass .61109235: about 20.5% of the effective readout mass. Even with that
weight, modeled utility is .374394 for Kxe2, versus .194151 for Kd1 and .148079
for Kf1. Thus the published policy prefers a risky capture under its current
objective and continuation values. This is not evidence of a missed knight or
a wrong terminal score. It also does not prove that the tradeoff is correct in
the actual opponent distribution or that the safer moves would win.

The saved action values include tiny floating excursions, e.g. -1.0000000000000004.
This establishes that near-bound roundoff occurs, but does not recover the missing
offending value in the earlier carried-boundary crash. That numerical repair is
still required before new cross-turn continual games.

## Setup defect and V2 correction

V1 required the reconstructed previous belief to be both fully enumerated and
nonempty. The production ledger deliberately permits a valid current partial
snapshot. Both failing histories originally played from such partial snapshots
at the previous endpoint. V1 did not log completion and size separately when
the assertion failed, so the exact new-run cause cannot be asserted afterward.

V2 removes this artificial full-enumeration prerequisite. It logs native stats,
completion, size, endpoint and digest, validates the current ledger snapshot,
then lets the unchanged controller process the final transition under its real
budget. Empty or incomplete prior data are not themselves a pass: the resulting
timed decision must still produce a legal complete current policy without an
emergency decision. No extra preparation or decision time is granted.

The candidate, root allowances, timing fractions, scoring and thresholds are
unchanged. The runner enforces eight lanes before dispatch. The three completed
postmortems are not rerun. Eight new contexts are selected by the same rule from
v3 frozen-v5 screen indices 2, 6, 7 and 11, both colors, using fresh 883-series
seeds. These are new private prefixes, not an independent game-strength sample.
No failed case is replaced in V1 or counted again in its totals.

V2 retains the original 16-decision, no-emergency/no-restart/no-overrun gate;
at least twelve decisions must refine and one must add worlds. Any failure
stops the study, with no automatic games or parameter adjustment. A passing
qualification can support separately registered full-game safety and screens.

Evidence: `results/discovery-clock-review-2026-11-12-v1.json`.
V2 protocol: `benchmarks/plans/sketch5-discovery-clock-2026-11-12-v2.json`.
