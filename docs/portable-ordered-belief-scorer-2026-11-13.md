# Portable scoring for the two-order belief model

The NumPy-only scorer now supports forward and reverse decoding while preserving
the physical meaning of every square. The equal-mixture score uses the sum of
component probabilities, computed with log-add-exp, rather than averaging log
scores or choosing the more favorable board. Both component scores must complete
before any result is returned. The inherited default remains unchanged.

This is a conditional search interface: it scores supplied enemy placements.
It does not create full chess states, reconstruct hidden rights, certify history,
or change any root, Resolve prior, move policy or submission. The active model
study was neither modified nor used for this qualification.

The registered local qualification completed at 17:09:13 UTC in 8.98 seconds
under the compute lock. It used untrained weights and four already-consumed
training perspectives, not live model snapshots or model-selection data.

| Check | Result |
| --- | ---: |
| Private observations / decisions | 304 / 152 |
| Forward/reverse mask entries exactly matched | 1,053,696 |
| Prefix inventory features exactly matched | 3,932,160 |
| Maximum single-placement log-score error | 0.00000656 |
| Maximum 256-placement mixture log-score error | 0.00000418 |
| Forced deadline interruptions, no partial publication | 40 / 40 |
| Malformed placement/order/endpoint cases rejected | 12 / 12 |
| 256-placement scoring p95 at encoded endpoint | 65.24 ms |
| Exported weight bytes | 535,104 |

Default-off and forward-mode outputs matched the existing portable scorer
exactly. Root permutation and duplication preserved individual scores. A clean
subprocess loaded the exported model without importing Torch. Encoder state and
spatial features matched the Torch reference within 0.00000021.

The latency is a local Mac measurement after history encoding. It does not
include a cold replay, root extraction, Resolve construction or a move search,
and is not an arena measurement. These untrained-weight arithmetic results do
not establish predictive quality or a stronger bot. A trained candidate still
needs its frozen prediction gates, fresh-family qualification, trained portable
parity and separate playing evidence.

Implementation: `research/belief_runtime_ordered.py`.
Protocol: `benchmarks/plans/local-ordered-belief-runtime-2026-11-13-v1.json`.
Evidence: `results/local-ordered-belief-runtime-2026-11-13-v1/review.json`.
All 111 source/input pins passed before and after execution. No failure occurred.
