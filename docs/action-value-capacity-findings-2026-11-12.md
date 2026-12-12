# Action-value collector repair: qualified, no strength claim

The capacity-aware collector passed its complete fresh qualification and an
independent audit on November 12. The actual bot and search remain unchanged.

V1 corpus stopped after 561 clean source episodes, one failure and 206 unstarted
sources. No continuation targets or models were produced. Black at ply 31 in
parent 512 returned legal c8e6 from a retained 96-iteration policy. It had 14,943
compatible worlds and completed evaluator queries. At 7,958 nodes, the next
possible 256-child expansion exceeded the existing 8,192-node guard. This took
0.54 seconds of 20 allowed. The collector's demand for exactly 128 iterations was
wrong for this valid bounded search endpoint.

Two observer-only replays reproduced the original failure without changing the
15 previous Black decisions. The repaired collector preserves the original stop
and policy, records why it stopped, and accepts only verified completed capacity
endpoints. Deadlines, incomplete enumeration/evaluator work, missing policies,
errors and illegal actions remain failures. Local contracts rejected 12 invalid
cases. The original parent target was 56; diagnostic qualification targets 31
deliberately to clone immediately after the capacity stop.

The first qualification runner itself failed: it tried to update progress using
a create-only artifact writer. Its 16 clean worker attempts and one unstarted
task remain preserved as a failed batch. V2 uses the existing atomic progress
writer and fresh validation seeds. Actor and classifier hashes stayed fixed.

## Completed V2 evidence

- All 17 workers passed in 107.1 seconds on Sketch5, up to 16 disjoint CPU lanes.
- Eight fresh frozen/repaired pairs matched all 390 ordinary decisions: chosen
  move, actual solved policy, historical values, private state, RNG and completed
  evaluator-query history.
- The consumed failure reproduced all 31 preceding decisions across both players,
  the known c8e6/96-iteration endpoint, and two exact restored follow-up decisions.
- Official-referee/private-input checks, checkpoint state audits, legal moves,
  elapsed limits and provenance checks passed. The independent local audit
  verified 1,209 available pins out of 1,329 remote pins; remaining pins identify
  Linux-only runtime files and were checked before/after remotely.
- The supervisor 3593752 was independently verified absent after completion.

Evidence: `results/action-value-capacity-review-2026-11-12-v2.json` and
`results/sketch5-action-value-capacity-2026-11-12-v2/`. The exact protocol is
[qualification V2](action-value-capacity-qualification-v2-2026-11-12.md).

This qualifies data collection and restricted controller cloning after a tree
capacity stop. It does not establish a stronger playing policy, arena-clock
equivalence, deadline recovery, or an action-value model. Do not resume or fit
the failed corpus. Next register a fresh corpus with explicit bounded-work
semantics and fresh source/continuation seeds, preserving all original negatives.

The 1,910 audited public games already meet the both-team top 20 snapshot filter.
No more were downloaded. Public played actions support policy learning, but
the proposed action-value targets require our own private search/controller
state and paired alternative-action continuations.
