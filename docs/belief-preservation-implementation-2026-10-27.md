# Independent belief-preservation candidates

The user authorized implementing and testing the storage ideas on October 27.
The protocol is `benchmarks/plans/sketch5-belief-preservation-2026-10-27.json`.
Both modes start directly from frozen Linux Adaptive and are mutually exclusive.
Their common executable exposes `--belief-storage exact` or `--belief-storage backlog`;
omitting the option retains the incumbent behavior. No previous experimental
model, timing, recovery or evaluator changes are combined into either arm.

| Arm | Preserved mechanism | Adaptations and limits |
| --- | --- | --- |
| Exact support | [Obscuro](https://arxiv.org/html/2506.01242v2) separates the complete compatible-position set from sampled search roots. | Enumeration, deduplication, cleanup and publication resume after deadlines. Search requires a fully current complete set. A million-successor cap stalls explicitly without discarding the input. All work is charged to our total turn clock, unlike the paper's enumeration-excluded search budget. |
| Saved-parent backlog | [StrangeFish2](https://github.com/ginoperrotta/reconchess-strangefish2/blob/master/strangefish/strangefish_mht_core.py) saves unexpanded parents, records later private events and revisits recent backlogs when active support is low. | Keeps its 1000 active / 30 refill thresholds, with FoW observation rules and resumable depth-first replay. No opponent-turn work. Only current-history descendants enter search. The traversal order induces sample bias; these are compatible boards, not a calibrated posterior. |

These reproduce individual storage mechanisms, not the full published bots.
Darkboard's metapositions and Penumbra's opponent-information particles need
larger changes to inference/search and are outside this cohort.

Both candidates retain the incumbent's 256-root ceiling, depth-one Stockfish,
one-second loop, search reuse and total-turn controller. Belief work, including
saved work and publication, receives the same 35 percent allowance. Exact
tracking can therefore lose usable search time despite preserving possibilities;
the backlog can search earlier but its active subset can omit the true state.
Neither outcome is assumed to improve playing strength.

Correctness checks compare interrupted and uninterrupted support, append evidence
while work is suspended, verify full backlog drain, distinguish capacity from
contradiction, and check disabled-mode parity. A separate Python rules oracle
checks twelve fresh short private histories. It never feeds hidden state into
the candidate. These are engineering tests; the actual strength evidence comes
from eight safety games and twenty-four normal-clock games per eligible arm.
All tests run on Sketch5 under the existing source/compute locks.

Each complete screen must score at least 15/24 with zero forfeits on either side
and clean clocks/provenance. At most one candidate can proceed to a separately
registered confirmation. No combined candidate, automatic promotion, parameter
search or seed reroll is part of this study.

The remote status reader also needed a small repair: a historical job PID reused
by another account caused `os.kill(pid, 0)` to raise `PermissionError`, aborting
the entire status command. The client now reads ownership and command metadata
without changing a running worker's source. Authentication errors remain errors.

Implementation and result status are recorded in coordinator `beliefPreservationStudy`
and the versioned output's `progress.json`; this note makes no unverified test or
strength claim.
