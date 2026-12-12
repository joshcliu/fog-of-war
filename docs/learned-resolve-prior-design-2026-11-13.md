# A learned prior for the existing Resolve solver

This is a conditional design and source audit, prepared while the inventory
model's independent review runs. A separate finite-game interface contract is
now implemented and qualified below. This does not qualify a model, change the
submission or select settings from held-out results. The model must pass its
existing prediction gate before a playing integration is considered.

## The mathematical interface

Obscuro Appendix C.3 allows a positive prior over the opponent's root information
sets in Resolve. Its implementation mixes uniform mass with reach probabilities
from the previous strategy. Maxmargin instead lets the adversary choose the
root; it does not use this prior. This suggests a possible place for a learned
placement model, without replacing the subsequent adversarial search.
[Primary source, C.3](https://arxiv.org/html/2506.01242v2#A3.SS3).

Our inference is narrower: a learned prior could change how strongly the finite
Resolve solve emphasizes its existing worlds. It would not be a carried
blueprint strategy, a counterfactual value, a certificate of historical
reachability, or a remedy for missing root support. The paper's theoretical
guarantees do not automatically carry over to our sampled, approximate engine.

## Verified release implementation

Inspected archive: `dist/fogitos-selected-2026-11-13.zip`, SHA-256
`55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d`.
These are the actual packaged files, not an assumed matching working tree:

| Archive member | SHA-256 |
| --- | --- |
| `correctness/source/src/fow_chess/engine_v2.py` | `d1fc263384ea996d0290ae8ec610562439c0a6eb817a812bf60bdbe3d75068b7` |
| `correctness/source/src/fow_chess/cfr/gt_cfr.py` | `9d31454767ccb1d4aaf6aacec50bcdd84b5d4bade067a6f41ecca74039ea1a07` |
| `correctness/source/src/fow_chess/cfr/gadget.py` | `6e7d4f5c92613c0f18b3af7b58f7a1d29088c1414c77562fea5673e54a5643a2` |

The search-root selection is in `engine_v2.py` around line1043. Other guard
paths also use the enumerator's sampling method. A global replacement of that
method would change multiple mechanisms and should not be the initial test.

In `gt_cfr.py`, `_nonuniform_resolve_alpha` at line1436 computes an even mixture
of normalized carried reach and uniform mass. It returns `None` when carried
reach is unavailable. The iterative solve constructs `ResolveGadget` around
line1826 with this prior, separately from its per-world exit values.

In `gadget.py`, `world_weights` at line95 multiplies the prior by the opponent's
current follow probability. It deliberately leaves this product unnormalized.
The follow/exit regrets and exit values must remain intact. Directly replacing
these effective weights with neural probabilities would implement a different
algorithm. The constructor checks only total positive mass and length, so a
new interface must additionally reject negative or nonfinite entries.

## Proposed narrow comparison, if the model qualifies

Keep the same uniformly sampled search roots, full FENs, guard evidence, native
tree, exit values and resource envelope. Score only those roots from the current
private-history endpoint. Change the positive Resolve prior through an explicit
argument; do not masquerade model likelihoods as `blueprint.reach`. Preserve
the default-off path exactly. If a nonuniform existing prior is active, treat
its replacement as part of the declared treatment and report it.

The neural model assigns probabilities to placements, not hidden rights. For
the finite sampled set, group roots with the same placement. Normalize model
log likelihoods across distinct placements with log-sum-exp, then split each
placement's mass uniformly among its represented rights variants. A declared
positive uniform component over root entries preserves their support. This is
an explicit finite-set heuristic, not a posterior over all legal histories.
Report repeated placements and the mass allocation. Do not silently multiply
a placement's learned mass by its number of FEN variants.

Private encoding, constraint construction, placement extraction, likelihood
scoring and prior construction must all be charged to the ordinary turn clock.
The entire prior is committed atomically. On interruption, retain the original
prior and remaining ordinary search budget; do not insert a partial vector or
start an additional late inference. New observations invalidate old endpoint
scores. All sampled roots keep their existing state and rights.

A subsequent protocol must fix its model selection rule, positive mixture,
budgets and fresh evaluation seeds before running. Qualification should check
endpoint integrity, permutation and duplicate handling, finite positive mass,
default-off parity, exact follow/exit-weight arithmetic, elapsed costs and
deadline retention. Then compare decisions and full games under the same turn
envelope, recording actual search work. Prediction quality alone is not a
strength claim. No mixture value or playing experiment is selected here.

This complements [the earlier interface review](joint-belief-search-interface-2026-11-13.md).
It offers a separate alternative to weighted root resampling, whose probability
and inclusion-weight semantics are more complicated. It does not authorize
combining both changes in the first test.

## Completed interface contract

`research/resolve_prior.py` now compiles a positive finite-root prior from
placement likelihoods. It binds the result to an ordered list of full-state
identifiers and a private endpoint, validates finite scores, splits placement
mass across represented variants, and returns nothing partial on a deadline.
It has no playing-bot hooks. Callers still have to produce authentic endpoint
identifiers and placement encodings; a matching synthetic string in this
contract does not establish real private-history provenance.

The registered local protocol
`benchmarks/plans/local-resolve-prior-contract-2026-11-13-v1.json` passed in5.19s
under the compute lock. It used synthetic seed101200001 and the unchanged
gadget loaded from the exact submission ZIP, with no trained model or gameplay
data. For24two-action/four-world games, the opponent retained its real follow
and exit updates. Twenty thousand iterations per case approached the exact
piecewise-linear optimum within0.00001815 utility (the bound was0.01).
This is a finite-game arithmetic check, not a FoW convergence or strength result.

Other checks passed:128uniform-prior updates identical to the default gadget,
24root permutations, exact duplicated-placement mass,12invalid input cases,
stale endpoint/reordered-root rejection, and9atomic deadline interruption
points. All-exit weights remained zero and all-follow weights retained the
prior, verifying that the effective weights are not accidentally renormalized.
Input hashes passed before and after. The protocol and results remain frozen at
`results/local-resolve-prior-contract-2026-11-13-v1/review.json`.

This uses a one-half uniform mixture only as an engineering fixture. It does
not select a playing hyperparameter or authorize a playing experiment. Next,
if the independent prediction gate passes, qualify trained portable inference
and the actual engine argument/endpoint wiring under a separate protocol.

## November 13: controls required by the actual-root audit

The [completed release-root audit](root-prior-interface-audit-2026-11-13.md)
found repeated enemy placements in 322 of 3,223 nonempty decisions. Uniform
root-entry mass and uniform distinct-placement mass differed by up to 1/3 in
total variation. Therefore a later comparison needs a structure-only control:
uniform mass over distinct placements, split across their represented variants,
using the same declared uniform-root mixture as the learned treatment. Compare
that control with the original release and with learned placement likelihoods.
This separates allocation over variants from learned information; neither the
mixing coefficient nor a playing protocol is selected here.

The model's training distribution is another explicit limitation. Ataraxos
trains beliefs from its final self-play policy and uses that policy for rollouts
and value estimates. Its action values consequently describe that self-play
setting. [Primary source, belief modelling and test-time search](https://arxiv.org/html/2511.07312v2).
Our public-game model sees a mixture of teams and versions. It is not the exact
posterior of an arbitrary arena opponent, and its probabilities are not the
previous strategy's reach probabilities. This is why the proposed role remains
an explicit finite-root prior with a full-support component and controlled
playing tests, rather than a claimed replacement for safe resolving.

These are design constraints only. The spatial development study and its gates
remain unchanged; no trained model is integrated and the submission is intact.
