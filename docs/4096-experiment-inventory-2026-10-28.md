# The 4,096-board experiments and the renewed 100-game run

Fetched the existing Sketch5 result directories on October 28 and reconciled
each screen summary against the unique seed/color game records. The four
completed normal-clock screens below contain 96 distinct games. They are
separate candidate configurations and must not be pooled into a single score.
All used frozen Linux Adaptive as opponent and 180+2 clocks, with zero recorded
forfeits. None reached 15/24.

| Candidate | Games | Points | W / D / L | Directory under `results/` |
| --- | ---: | ---: | --- | --- |
| 4,096 auxiliary particles, clock-scaled root target up to 4,096 | 24 | 7.5 | 7 / 1 / 16 | `sketch5-clock-breadth-2026-10-27` |
| Same, with checked auxiliary-to-main recovery | 24 | 13.5 | 13 / 1 / 10 | `sketch5-aux-recovery-2026-10-27` |
| Same recovery/model, with anytime policy retention | 24 | 13 | 12 / 2 / 10 | `sketch5-anytime-screen-2026-10-27` |
| Same anytime/model/recovery, with upward adaptive search time | 24 | 12 | 12 / 0 / 12 | `sketch5-adaptive-time-screen-2026-10-27` |

Here 4,096 refers to two ceilings: the auxiliary model particle count and the
root target. Actual populations and roots depend on available support and the
controller; it does not mean 4,096 boards were searched every turn. The last
row is the combined adaptive-timing + anytime + 4,096 configuration discussed
most recently. Differences between these separate small screens are not a
controlled head-to-head ranking.

## What happened to the 100-game request

The request was real. After the 13.5/24 auxiliary-recovery result, we prepared
[a 100-game protocol](../benchmarks/plans/sketch5-aux-recovery-100-2026-10-27.json)
using the unchanged candidate and fresh pairs 81001–81050. Before dispatch, the
work moved to anytime search. The extension remained on hold; it never launched.

At the time of this fetch, this was confirmed by the coordinator's
`auxRecoveryExtendedStudy.launched=false`, the historical handoff, absence of its job in the freshly fetched remote job
inventory, and absence of its output directory. There is no 100-game result to
report or recover. The subsequent 24-game anytime and adaptive-time screens are
different binaries/configurations, not partial output from that extension.

The older Mac **128-root** study did start a planned 100-game confirmation. It
was stopped at the user's request after **60 games, 23.5 points (19W/9D/32L)**.
That is a different study/platform and remains stopped. See
[its report](search-and-value-study-2026-10-20.md).

## Evidence

- Fetch/reconciliation record:
  `results/research-round-2026-10-20/historical-4096-audit-2026-10-28.json`.
- Each directory above contains its `screen-summary.json`, individual replays,
  clock audits, protocol identifiers and source/runtime hashes.
- Replays are available to the local viewer after this fetch. The existing
  dashboard has some older hardcoded study cards; the result files and this
  inventory are authoritative for these later studies.
- No old batch was resumed, no outcomes overwritten, and no new games launched.

## Renewed request on October 28

After reviewing this inventory, the user explicitly requested the 100-game run.
The [new dated protocol](../benchmarks/plans/sketch5-aux-recovery-100-v2-2026-10-28.json)
preserves the 13.5/24 candidate, both 4,096 ceilings, clocks and unused seed pairs
81001–81050. It separately records a launcher version change; all frozen bot,
engine, model and referee hashes must still match. This candidate predates the
anytime and upward adaptive-timing changes. The earlier failed screen remains
recorded separately and will not be pooled with these games.

Job `sketch5-aux-recovery-100-v2` launched on October 28 at 19:53 UTC
(3:53 p.m. EDT) and completed at 23:45 UTC (7:45 p.m. EDT), after about
3 hours 52 minutes. Frozen-artifact verification and all three preflight test
suites passed. Output is `results/sketch5-aux-recovery-100-2026-10-28`.

The complete result is **58/100 points: 53 wins, 10 draws, 37 losses**, with zero
forfeits on either side or clock anomalies. Its paired 95% bootstrap interval is
**49%–67%**. The observed advantage is inconclusive and fails the declared
60-point and lower-bound-above-50% criteria. No default change or further run
was launched. All 100 unique games and 50 complete color pairs were reconciled
against the individual records in `local-completion-review.json`.

The candidate made 24 checked auxiliary recoveries and used fallback on
224/4,292 decisions (5.2%). These are mechanism counts, not causal estimates
of the recovery feature's strength. Current state is recorded in coordinator
`auxRecoveryExtendedStudy`; the original October 27 protocol remains untouched.

## Gameplay review and tuning priorities, October 28

The user requested gameplay analysis before tuning. The frozen 58/100 candidate
is a useful working parent for the next comparison; this does not change the
repository incumbent. All 100 replay move sequences, both players' observations,
candidate move/telemetry alignment and terminal board states were checked by
`benchmarks/aux_recovery/gameplay_review.py`. Its saved output is
`results/sketch5-aux-recovery-100-2026-10-28/gameplay-review.json`.
Referee truth labels what happened afterward; it never enters a playing policy.

### Two different kinds of loss

Of 37 losses, **15 ended during depleted-belief fallback and 22 ended after a
completed search**. Ten of the latter used at most 256 root boards. Thirteen
ended with an unpruned main belief. More roots cannot solve every failure.
Thirty-six losses involved an attacker hidden before the final move. On the
referee's actual board, 33 had an immediate-survival alternative; that is not
evidence the player could identify it from private information or eventually win.

Games with any fallback scored 6/21; games without fallback scored 52/79.
These groups differ in difficulty and trajectory, so this is not a causal
estimate of the benefit of removing fallback. White scored 34/50 and Black
24/50. That suggests inspecting Black's trajectories, but does not establish
an opening improvement or justify an opening-frequency search.

### First priority: the existing immediate-risk tolerance

An exact private-history diagnostic reconstructed seven previously unrun losing
positions with at most 256 possible boards and no live main-pool pruning. Every
reconstructed count matched the live count, every true board was included, and
no reconstruction pruned. These are exhaustive **unweighted support fractions**,
not calibrated probabilities of the opponent's actual position.

| Game / candidate | Original move | Immediate loss fraction | Smallest available fraction | Interpretation |
| --- | --- | ---: | ---: | --- |
| 81009 White | Kg3-h2 | 6/80 = 7.5% | 0/80, b4-b5 | Avoidable immediate exposure across the exact support |
| 81015 White | Kg1-h2 | 2/6 = 33.3% | 2/6 | Selected move already minimizes this risk |
| 81017 Black | Rf8-a8 | 19/19 = 100% | 19/19 | Final position already lost under this criterion |
| 81018 Black | Kc4-c5 | 55/186 = 29.6% | 51/186 = 27.4% | Small tradeoff; a loose guard should leave it alone |
| 81028 White | f2-f4 | 1/11 = 9.1% | 0/11, several moves | Opening exposure despite representing all 11 possibilities |
| 81033 White | Kd3-e3 | 64/244 = 26.2% | 1/244 = 0.4%, Kd3-c3 | Large avoidable support-risk gap |
| 81039 Black | Kf4-e3 | 5/30 = 16.7% | 0/30, g5-g4 | A pawn move avoids every immediate threat in the support |

For a concrete example, 81028 White played
`1.d4 Nf6 2.Nf3 e6 3.Nc3 c5 4.e4 cxd4 5.Nxd4 Nc6 6.Nxc6 bxc6
7.e5 Nd5 8.Ne4 Qa5 9.f4`. The queen on a5 was hidden from White and attacked
the e1 king through b4/c3/d2. The model had all 11 compatible boards and
186.9 seconds left. Moves such as `c2-c3` or `Bc1-d2` avoided immediate king
capture on all 11 boards. This is a risk-selection example, not evidence
that deeper Stockfish or additional particles would solve the decision.

The frozen binary already supports `--risk-guard 0.05`. It evaluates up to
512 main-belief boards, preserves the chosen move if its immediate loss fraction
is within five percentage points of the minimum, and otherwise selects the
highest existing search utility among moves inside that tolerance. It spends
at most 30 ms inside the existing turn deadline and only runs after a solved
search. The seven-case audit predicts that the criterion would flag **four**
recorded decisions. It does not recover the original action utilities or prove
four counterfactual wins. For supports larger than 512 it is a sample estimate,
and it cannot help when belief has depleted.

This parameter existed before this analysis; 0.05 was not selected by sweeping
these seven outcomes. The older small Mac guard experiment scored only 2/8
points on a different parent. Preserve that negative evidence. The proposed
comparison is a new guard-on versus guard-off test on the frozen recovery parent,
not a claim the guard is already validated.

### Second priority: search roots separately from stored particles

| Actual root boards | Decisions | Mean construction time | Median expansions beyond fresh roots, upper bound | Median CFR iterations |
| --- | ---: | ---: | ---: | ---: |
| 1–64 | 1,355 | 0.020 s | 42 | 80,087 |
| 257–1,024 | 603 | 0.386 s | 11 | 4,026 |
| 2,049–4,096 | 1,253 | 2.118 s | 2 | 187 |

The expansion difference can include carried-root expansion, so **two is an
upper bound on median deeper expansions**, not a measured tree depth. In 147
of the broadest decisions, there were zero expansions beyond the fresh roots.
Positions in the bins differ; this is a mechanism clue rather than a causal
breadth comparison. The search loop plus final settling took a median 1.102 s
after construction. Logged `searchSeconds` includes construction and must not
be interpreted as pure deeper-search time.

A separate single-parameter trial can reduce `--worlds 4096` to `--worlds 2048`
while keeping `--model-particles 4096`, recovery and the one-second loop fixed.
That tests the breadth/work tradeoff without changing belief storage or adding
upward adaptive timing. It can fail by omitting important hypotheses; measure
that as well as additional expansions. Do not combine it with the guard in its
first screen.

### Third priority: preserve diversity in the auxiliary model

The tracker became empty 74 times; 54 were reseeded from the still-valid main
belief. It had **zero timeout aborts**, a 76.6 ms p95 update and a 197.1 ms maximum
under its 250 ms cap. Raising only that cap has no direct support from this batch.
Twenty-four checked recovery transfers succeeded. For example, 81005 White
recovered 4,096 states at ply 20 and continued searching through its win; 81003
Black recovered at ply 57 and later used a hidden queen on c1. These establish
that recovery can work, not that either win was caused by it.

Conversely, 81050 Black recovered 4,096 boards at ply 19, lost both usable pools
at ply 25, then played nine fallback decisions before losing. At the invalidating
update, the previous auxiliary set had already shrunk to 35 boards. Merely raising
a time limit would not recover branches discarded earlier.

An 8,192-particle capacity trial is plausible after a support/latency diagnostic,
but it is **not safe to launch by changing that flag alone**: the frozen
`AuxRecovery::prepare` rejects more than 4,096 states as an integrity error.
An independent candidate must first reconcile the transfer limit and capacity,
test atomic transfer and deadlines, and keep search roots separately fixed.
The model's fixed 80% heuristic / 20% uniform opponent mixture and 0.8 softmax
temperature also affect diversity; neither has been calibrated by this game
batch. A later single-parameter mixture test is more interpretable than changing
particle count, weighting, root count and timing together.

### Proposed next comparison

First test only `--risk-guard 0.05` against the **unchanged 58/100 candidate**.
Keep both 4,096 ceilings, one-second search setting, recovery, engine, resources
and 180+2 clocks identical. Run focused correctness/private-history diagnostics,
eight short-clock safety games, then 24 fresh color-balanced games. Require
15/24 points, zero forfeits on either side and clean clocks/provenance before a
fresh 100-game confirmation. Independent replication and checks against frozen
Linux Adaptive would still be needed before a default proposal. No new strength
games or bot changes were launched by this analysis.

Evidence and diagnostic limitation: `results/sketch5-aux100-exact-audit-v2-2026-10-28/`
contains the seven exact audits and `threshold-review.json`. The first diagnostic
version stopped on 81001 White because its input generator omitted post-own-move
observations. Its failed output and source are preserved. V2 corrects that
protocol and uses only the seven unrun cases; the failed case was not rerun.
The existing 100-game scores are unaffected.
