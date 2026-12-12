# Streaming private-history witnesses — November 13

This is a separate qualification after the fixed-suffix feasibility study. It
does not change the submission checkpoint or select moves in a playing bot.

The previous prototype could reject impossible intermediate continuations by
checking a whole already-known suffix. It produced additional valid endpoints,
but initialization was outside its timer and its history never grew. This study
tests whether that mechanism remains useful with incoming observations and
charged online checkpoint construction.

## Implementation

An isolated `StreamingWitness` native API retains unfinished DFS trajectories.
Appending an observation moves every published endpoint into a continuation
task, clears the old publication, and preserves the other cursors. A root state
is published again only after satisfying the entire current private ledger.
The existing immutable `SuffixWitness` and bounded queue APIs remain present.

The bounded queue may fork a full exact checkpoint only when complete,
nonempty and never truncated. Copying/sorting the native states is charged to
the candidate's update time; there is no free precomputed checkpoint. The fork
does not modify the main queue. After that queue becomes truncated, the candidate
may resume witness work for at most eight decisions. No fresh sampling or cursor
reset occurs when a new observation arrives. Witnesses are biased proposals,
not a posterior estimate or permission to treat all scenarios as equally likely.

## Registered comparison

Protocol: `benchmarks/plans/sketch5-streaming-witness-2026-11-13-v1.json`.
Runner: `benchmarks/suffix_witness/streaming_study.py`.
Output: `results/sketch5-streaming-witness-2026-11-13-v1`.

Twelve historical streams use the second and third seed families from each of
auxiliary recovery, all-game Resolve and Idle Budget, both colors. Selection is
by seed, not outcome. They were not consumed by suffix diagnostics, although
some gameplay was previously inspected. Actors receive only private observations,
their own recorded moves and clocks. True boards and hidden opponent moves are
excluded. These are fixed-history diagnostics, not fresh games or strength scores.

Both arms reserve one second for search and 150 ms for output, then receive the
same update allowance, capped at 1.75 seconds. The ordinary phase gets at most
one second or 30% of the normal turn allowance. The control spends remaining time
on its existing queue; the candidate spends it on checkpoints or suffix replay.
All initialization, append, checkpoint and publication work is included. The
reserved search is not run in this diagnostic. Independent replay and read-only
membership audits occur afterward and cannot alter decisions.

Old API regressions and sixteen four-event exact-support cases precede all twelve
streams. Every emitted trajectory must replay legally and match private history.
The mechanism gate needs at least four eligible streams and at least two streams
with two consecutive recovery turns, each containing at least sixteen distinct
placements and four placements absent from the entire matched control set.
There must be no additional empty-support endpoint and no timing or provenance
failure. Failure preserves the version; no replacement cases or automatic games.

Up to twelve disjoint four-logical-CPU lanes run under parent source/compute
ownership, with 8 GiB per-worker and 64 GiB aggregate RSS watchdogs. GPU work is
not useful here. Defaults, frozen opponents and both paused automations remain
unchanged. Completion and independently checked results will be recorded below.

## Completed result

The study completed at10:32:40UTC in99.9seconds. Supervisor1489355 was verified
absent and all evidence fetched. Both the old immutable API and sixteen new
four-event contract cases passed. The new contracts independently replayed3,283
trajectories, including ledger growth while replay was pending and continuation
after publishing complete endpoints. No main-queue algorithm was changed.

All twelve streams completed536paired decision contexts. Five streams triggered
replay, four met the consecutive-diversity criterion, and none introduced an
empty-support endpoint relative to the control. The registered mechanism gate
**passed**. Thirty-nine recovery calls emitted1,161witnesses, independently
replayed again after fetching. Checkpoint construction peaked at102.4ms; total
charged update time stayed below1.7501seconds. Unspent ordinary-update allowance
could be used by replay, so a recovery slice could use nearly the entire1.75s
allowance, not only0.75s.

| Historical stream | Recovery calls | Consecutive useful pairs | Control / candidate empty decisions |
| --- | ---: | ---: | ---: |
| Auxiliary101220002White | 8 | 1 | 0 / 0 |
| Auxiliary101220003White | 8 | 2 | 11 / 0 |
| Auxiliary101220003Black | 8 | 0 | 0 / 0 |
| Resolve101220103Black | 8 | 3 | 0 / 0 |
| Idle101220202White | 7 | 6 | 0 / 0 |
| Seven other streams | 0 | 0 | 0 / 0 |

This is not a strength result. Post-decision referee audit found the exact actual
placement in witnesses on only2of39recovery calls, both in the first stream at
plies28and30. Missing the exact board does not prove that a scenario set is
useless, but extra valid boards alone do not establish useful threat coverage.
Several32-world outputs descend from only1–3checkpoint ancestors. The sampler
can therefore concentrate despite publishing many distinct placements; do not
treat these as32independent posterior samples.

The11-versus0empty comparison also needs careful attribution. All eleven control
empty decisions occurred atplies54–74, after candidate replay exhausted its eight
call allowance. The candidate had0witness outputs at those endpoints and relied
on its main queue. Different queue work/pruning schedules caused that difference;
this is **not eleven direct witness rescues**. No current-emergency rescue was
demonstrated in these streams.

## Independent review and next decision

`results/local-streaming-witness-review-2026-11-13-v1/review.json` independently
verified all1,161published trajectories, private-input extraction, checkpoint
eligibility, timing and the unchanged main-queue algorithm. An intentionally
corrupted trajectory was rejected. It rehashed76locally available files and
checked82remote pre/post pins. The full-control membership counts were audited
through their native read-only implementation and exact-support contracts;
unlogged full control sets were not independently reconstructed. The separate
review protocol freezes665artifacts.

The component is ready for a separately registered playing-controller
qualification, not a submission. The first integration should let a legal
current witness set supply search only when the ordinary queue is empty,
explicitly label its origin and retain existing completed-policy protections.
This tests the intended benefit without assuming DFS samples are calibrated
enough to replace ordinary nonempty roots. Preserve this version as the control
for any later ancestor-diversity change. Normal-clock games must then determine
whether the component earns inclusion; these diagnostic results do not do so.

No games, default changes, uploads or automatic follow-on studies occurred.
The top-five goal remains unmet and active. Both automations remain paused.
