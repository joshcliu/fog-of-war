# Parallel Misty issue cohort — November 11, 2026

All 72 games are complete. None of the three candidates passes the 15/24
advancement rule against the frozen Linux combined-correctness Idle Budget
parent. There is no confirmation, default change or arena upload.

| Candidate | Full screen | W/D/L | Final parallel segment |
| --- | --- | --- | --- |
| Controlled growth100 | 9/24 | 9/0/15 | 6/11 |
| Depth-4 tactical leaf refresh | 10/24 | 8/4/12 | 4/11 |
| Both changes | 10/24 | 8/4/12 | 4.5/12 |

The first 38 games were serial; the final 34 used the user's new parallel
execution authorization. Bots, flags, original unplayed seeds, Stockfish,
180+2 clocks and game limits were preserved. The changed resource segment is
explicit: these are not 72 games under one unchanged execution environment.
All outcomes remain counted, including games with audit failures.

## Actual throughput and resources

Job `sketch5-misty-issue-parallel-remainder-2026-11-11-v1` ran from
18:13:27.917 to 18:23:48.476 UTC: **34 games in 10 minutes 21 seconds**.
The scheduler assigned 30 simultaneous lanes, each with two physical cores
and their SMT siblings: 60 physical cores / 120 logical CPUs in total.
Memory availability limited the initial lane count to 30; four games queued.
The scheduler reserved 16 GiB, budgeted 6 GiB RSS per game, and retained the
8 GiB per-process address-space limit. No GPU was used: these frozen bots do
not have GPU inference. Other users' processes were not changed.

The worker owned the source/compute locks, pinned disjoint lane CPU sets, and
verified 1,632 frozen source, runtime and evidence hashes before and after.
Host pressure was recorded rather than used to indefinitely block admission.
This demonstrates useful parallel throughput, not arena hardware equivalence
or proof that timing-sensitive decisions are invariant to concurrency.

## Failures retained

Neither side forfeited. Five games failed their stricter postgame guard audit:
six search decisions lacked a completed independent king-risk scan. Four
affected games belong to growth and one to tactical refresh; one affected
decision was the unchanged parent. The runtime deliberately retained its prior
move on scan cancellation, but the registered qualification required a complete
table. Therefore the cohort's integrity gate remains false. Legal completion
does not erase that failure or make these games eligible for promotion.

All 34 games had already started before the first failure was detected. The
scheduler admitted no further work after observing it and let active games
finish. No failed game was retried, replaced or removed. A strict independent
review initially rejected the known failure; that rejection is preserved.
A separate descriptive reader then reconstructed all 34 replays, checked both
players' private observations, actions and outcomes, and retained the failed
decision contracts. Its replay/score audit passed; `cohortClean` is false.
Its `partial` field means it reviews the 34-game execution segment, not all 72.

## What the private traces show

Across the parallel segment, candidates made 53 emergency decisions in 1,525
turns, compared with the parent's 13 in 1,523. Six of 19 candidate losses ended
on emergency decisions. In 18 of those 19 losses, the final search-root sample
omitted the true piece arrangement in the post-decision audit. That is evidence
about the small sample, not proof that the full belief had lost the true board.

Two losses separate missing information from the existing risk/value rule:

- Tactical refresh, 82810009 Black, input ply 31: the belief was exact at 855
  worlds and the guard scanned all of them. Kf7-e6 had immediate king danger
  in 33/855 worlds and search value +0.833. Ke8 and Kf8 had zero danger across
  the same full set, but values +0.352 and +0.313. They fell outside the guard's
  0.2 value band. The selected capture immediately lost despite a material lead.
- Combined, 82810011 Black, input ply 41: exact belief of 98 worlds, all scanned.
  Kc7-d7 had danger in 1/98 and value +0.727. Kb6 had zero danger but value
  -0.273, also outside the band. Again the chosen action lost immediately.

These alternatives only avoid immediate king capture in the modeled support;
they are not demonstrated game wins. Uniform world fractions are not calibrated
posterior probabilities. Another material-leading loss, tactical 82810009 White,
had no zero-risk alternative in its sampled table and would not benefit from
such an override.

The earlier [royal-priority study](misty-royal-priority-2026-11-02.md) already
tested a broader no-value-band override above 5% sampled danger. It finished
14.5/24 and did not advance. The two exact-belief examples above have risk
below that trigger. A possible new hypothesis would restrict intervention to
a genuinely exact, complete belief and full action census, then choose the
highest-valued zero-immediate-risk action without a value-band restriction.
That is **design only**, not an implementation, replay win, or selected bot.
It needs a distinct preregistered test and can still sacrifice material or
long-term winning chances unnecessarily. Do not silently retune the old rule.

## Evidence

- [Parallel execution protocol](../benchmarks/plans/sketch5-misty-issue-parallel-remainder-2026-11-11-v1.json), SHA-256 `829f7e149538a31a49b51a15da7c4275cafd7c2ce3013e44bef2e4341886cba3`.
- [Terminal gate and full scores](../results/sketch5-misty-issue-parallel-remainder-2026-11-11-v1/gate.json).
- [Descriptive independent audit](../results/misty-issue-parallel-descriptive-2026-11-11-v2/review.json), including every terminal private decision and material-loss window.
- [Preserved strict-review rejection](../results/misty-issue-parallel-review-attempt-2026-11-11-v1.json).

At 18:30 UTC, live status verified this worker and the subsequent CPU latency
worker absent. The paused automations and frozen checkpoints remain unchanged.
