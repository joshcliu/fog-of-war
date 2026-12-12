# Current action values and opponent-response diagnostic

This is a diagnostic on frozen Linux Fogitos v5, not a candidate or strength
screen. The November 4 objective trace already established that exported action
values are historical unweighted visit averages while Resolve uses changing
weights. We do not claim to have discovered that distinction again. The latest
guard screen scored12.5/24; better-looking displayed alternatives are not enough
to justify another guard.

The new question is whether the final current-policy action values survive an
opponent best response **within the same sampled finite tree**. A continuation
that looks good against an inadequately trained opponent at an off-policy branch
may be misleading. This diagnostic separates historical averaging, current world
weighting, and opponent-response effects without changing a decision.

## Frozen execution

Plan: `benchmarks/plans/sketch5-readout-response-2026-11-12-v1.json`.
Eight outcome-blind unique public game families are selected at plies24,25,40,41,
60,61,80,81 by SHA256 ordering with seed95820000. Exclude every teacher family and
all public-prior/guard-qualification V1/V2 families. Both teams in every source
game already passed the frozen top20 filter. No new downloads or substitutions.

Reconstruct each actor's complete observation/own-action history from the start.
Restoration gets120s, must complete with a nonempty current belief and the exact
private legal set. A paired parent/passive observer solve uses identical seeds,
128iterations and an explicit20s diagnostic allowance. This is deliberately
fixed work; it does not measure production clock performance. Bypass the optional
Python material guards equally in both arms, retain the independent king guard,
alternate paired execution order, and compare exact roots, policy, historical
values, chosen move, iterations, node count, belief digest and Python RNG.

The observer only retains references/last passed root weights during search.
After the decision, capture the native tree, current policies, frontier values,
and root-child matrix. No observation, referee truth, likelihood or score label
enters the actor. The tree remains immutable. Expansion bookkeeping and regrets
are untouched. Explicitly verify its complete visible-state fingerprint before
and after analysis.

## Independent finite-tree calculation

For every legal root action, force that action at the single shared actor root
information set. Keep the actor's other continuation strategies fixed. Report:

- current-policy expected value with uniform worlds;
- current-policy expected value with the last passed Resolve weights normalized;
- each corresponding value against an exact information-set opponent response;
- the historical displayed value, final policy and chosen action.

Use the existing independently checked finite-game solver. Validate perfect recall,
shared action sets, policy normalization and native/Python current values within
1e-9. Canonicalizing action order only permutes keys/children/probabilities; it must
not merge information sets. Zero-weight root occurrences are excluded only from
that weighted surrogate. All-zero weights make that surrogate unavailable, not
uniform. Preserve them and always report the uniform calculation separately.

Toy contracts require a known Kuhn equilibrium, brute-force agreement, rejection
of invalid information partitions, and an indistinguishable-world response that
cannot choose independently per world. Forcing an actor action must never improve
its value when the opponent switches to best response.

Resolve weights are not posterior probabilities. These finite surrogates omit the
exit gadget and keep existing frontier estimates; their gap is not full-game or
Resolve exploitability. Missing worlds, unexpanded threats, wrong leaf values and
the different depths of the frontier remain unmeasured. No action is labeled
objectively better and no strength inference follows from this diagnostic.

## Resources and stopping rule

Sketch5 only: up to8disjoint lanes of4logicalCPUs (2physical cores with SMT),
2startup slots,2GiB per worker,64GiB aggregate supervisor limit,32GiB host reserve,
600s per process and3600s study limit. No GPU is useful for this task. Existing
source/compute locks and process-tree cleanup apply. No retry, replacement case,
or plan/source edit after launch; preserve every failure.

Pass the mechanics gate only if all toy contracts and eight exact paired solves,
read-only fingerprints, legality, deadline, evaluator-lifecycle and native-value
checks pass. Descriptive ranking/response gaps have **no efficacy threshold** and
authorize no automatic games. A resulting candidate needs a separate prospective
protocol, fresh seeds, full-turn qualification and safety/screen evaluation.
Defaults, frozen artifacts and arena submission remain unchanged.
