# Deterministic private-update work

V2 completed six cases with unchanged provenance. Four passed seven restored
follow-up decisions. The cold-evaluator ablation changed values in all four
and changed the actual move in one. Two cases failed the initial observer check
solely because belief checkpoint bytes included different scheduling counters;
their sampled roots, policy, values, committed move, RNG and tree size matched.
The private reconstruction used the production enumerator's 5ms wall slices,
which can yield at different points on separate executions. Preserve V2 as failed.

V3 changes only off-clock observation completion in the diagnostic actor. It
advances the native belief in fixed chunks of 4,096 logical work items, using
the remainder of the existing 120-second global reconstruction allowance as
the cancellation deadline. Reaching that deadline fails; it does not truncate
silently or grant another allowance. Once native work is finished, the unchanged
ledger advance publishes its snapshot without performing more native work.

The checkpoint format, evaluator-query replay, opening-book validation, searches,
raw guard isolation, cold control, comparison fields and gates remain unchanged
from [V2](controller-checkpoint-repair-2026-11-12-v2.md) and the
[foundation](controller-checkpoint-foundation-2026-11-12.md). This is explicitly
fixed-work off-clock reconstruction, not production timed updates. Exact native
bytes remain required rather than deleting counters from the comparison.

Six fresh families and seeds 98130001–98130006 exclude V1/V2 and all other
consumed families. Resources are unchanged: six four-logical-CPU lanes, two
startup slots, 8 GiB per case/64 GiB aggregate, 900 seconds per case, 3,600 seconds
overall. All comparisons must pass; at least four families/six follow-ups are
required. No rerolls, automatic training, strength games, promotion or upload.
