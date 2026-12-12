# Can the learned prior score actual release roots?

The passive audit inspected every saved candidate decision and root from all72
completed submission-population games, without a model, engine, evaluator or
policy change. It replayed typed capture counts from private observations and
own actions, checked identical exports with truth/opponent inputs redacted,
and validated each root against that private endpoint. Referee reconstruction
and actual-placement labels were used only after the root analysis was fixed.
The official protocol snapshot confirms observations before every ply, including
queued observations received when a paused bot resumes; these intermediate
private observations are available to the actor, not extra replay-only inputs.

The registered600second local audit passed in20.38seconds under the compute
lock, with355source/input hashes unchanged. Two independent inventory
implementations agreed, and every actual placement was admitted by the masks.

| Measurement | All72games |
| --- | ---: |
| Saved decisions | 3,267 |
| Nonempty root decisions | 3,223 |
| Root entries | 80,806 |
| Roots compatible with private inventory and decoder masks | 80,806 |
| Decisions with an incompatible root | 0 |
| Decisions with repeated enemy placements | 322 |
| Decisions with identical first four FEN fields | 228 |
| Decisions with identical full FENs | 0 |
| Actual enemy placement present in sampled roots, posthoc | 1,261 /3,223 |

The44empty-root decisions comprise43emergencies and one opening-book move
(`population-misty-resolve-101220105-black`, ply3, `d5e4`). Empty roots must not
be equated automatically with fallback. This reconciles the earlier43emergency
count without dropping or changing any record.

## What this changes in the integration design

The inventory-constrained scorer can accept all saved roots in this cohort.
This is interface compatibility, not full-history certification, accurate model
probabilities, or proof that no future root will be refused. A future refusal
still needs atomic retention of the original prior rather than silent root removal.

A placement model does not distinguish castling/en-passant/counter variants.
Even with identical learned scores for each distinct placement, uniform mass
over placements split across variants differs from uniform mass over root
entries. Across nonempty decisions, the mean total-variation distance between
those two distributions was0.00640; the largest was1/3. At ply137 of
`population-auxiliary-101220003-black`,30roots represented10placements:
five placements had five variants each and five had one each. Uniform-entry
mass is1/6versus1/30per placement; uniform-placement mass is1/10for each.
These are alternative assumptions, not evidence that the existing uniform
root-entry policy is a bug.

Consequently a future learned-prior comparison should distinguish the
placement/variant allocation from the model's relative likelihoods. A
structure-only uniform-placement control alongside the unchanged release
would isolate that contribution. No mixture, training gate or current model
study has been changed by this audit; any playing comparison needs its own
registered protocol after prediction qualification.

Only39.1%of nonempty root samples contained the exact actual enemy placement.
This is not the full enumerator's truth-retention rate, and exact absence does
not imply that every relevant threat was absent. It does establish a limit:
reweighting cannot add an absent placement. Earlier move/reply audits separately
show both represented and missing threats. Support recovery and relative-state
weighting remain distinct problems; neither should be claimed as solved here.

Records:
- `benchmarks/plans/local-submission-root-prior-interface-2026-11-13-v1.json`
- `results/local-submission-root-prior-interface-2026-11-13-v1/review.json`
- Official protocol snapshot: `results/submission-composition-2026-11-13/official-starter-README.md`

This study did not use partial weights or predictions from the running spatial
model comparison. It makes no strength claim and changes no submission/default.
