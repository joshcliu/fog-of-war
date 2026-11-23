**Current research mission** — Build a challenger from submitted Fogitos v7 that exploits recurring search weaknesses and earns more points across a varied field. [Paired fields and private replay evidence](v7-hidden-mobility.md)

November 23 — Two frozen challengers played 384 matched Linux field games at 180+2 with zero forfeits. Unrestricted concealment scored 61½/96 versus 72½/96 for ordinary v7. Targeted concealment scored 70/96 versus 65/96, an opening-paired +5.2 percentage points (95% interval −3.6 to +13.5). Its direct score was 13½/24 against v7. Keep submitted v7 as incumbent. On four private cap crossings, grouping draw counters saved the complete belief in one and cut update time by 28%. [Findings and playable research archives](v7-hidden-mobility.md)



## Historical October handoff

# Research status — October 27, 2026

**Incumbent: frozen native Adaptive. No recent Linux candidate has been promoted.**
This page describes the repository handoff at **2026-10-28 00:30 UTC**
(October 27, 8:30 p.m. New York). Live jobs may have progressed since then.
Use `make remote-status` and `make remote-fetch` for current evidence.

## Running at the cutoff

Job `sketch5-belief-preservation-v1` was verified running on Sketch5. Both independent
storage arms passed native regressions, eight default-off fixed-work parity
decisions, 12 fresh private-history oracle streams, and eight short-clock safety
games per arm.

| Arm | Completed normal-clock games | Points | W / D / L | Status |
| --- | ---: | ---: | --- | --- |
| Exact support, resumable enumeration | 6 / 24 | 2 | 2 / 0 / 4 | Partial; no selection |
| Saved-backlog private-history replay | 6 / 24 | 2 | 2 / 0 / 4 | Partial; no selection |

These are audited completed-pair totals from `progress.json`, not a prediction
of the finished outcome. Neither arm had forfeits or clock anomalies in those
completed games. Safety scores (3/8 exact and 5/8 backlog) are reliability checks,
not comparable strength results. Complete both eligible screens before selecting
at most one candidate; no confirmation is automatically launched.

- [Protocol](../benchmarks/plans/sketch5-belief-preservation-2026-10-27.json)
- [Implementation and adaptation limits](belief-preservation-implementation-2026-10-27.md)
- Evidence after restore: `results/sketch5-belief-preservation-2026-10-27/`
- Candidate binary SHA256: `43436714e81aca9a10a6534448b34e20a1b71b0bd30682252fc7998715013aa4`

The repository cleanup did not deploy changes to the running worker.

## Completed Linux strength screens

Each row below is a separate 24-game, balanced-color, 180+2 cohort against the
frozen Linux incumbent. All listed rows finished below the 15-point advancement
threshold and had zero recorded forfeits/clock anomalies. Small differences
between rows with different seeds do not establish that one candidate is stronger
than another. No row justifies a default change.

| Candidate | Points / 24 | W / D / L | Evidence directory under `results/` |
| --- | ---: | --- | --- |
| Adaptive Stockfish depth | 14.5 | 13 / 3 / 8 | `sketch5-2026-10-25` |
| Reliability repairs V2 | 7.5 | 7 / 1 / 16 | `sketch5-reliability-repairs-2026-10-26` |
| Incremental recovery | 13 | 12 / 2 / 10 | `sketch5-incremental-recovery-2026-10-26` |
| Capture-history fallback guard | 12.5 | 12 / 1 / 11 | `sketch5-capture-history-2026-10-26` |
| Learned residual attacker | 9.5 | 9 / 1 / 14 | `sketch5-residual-attacker-2026-10-26` |
| 4,096 model particles / clock-scaled roots | 7.5 | 7 / 1 / 16 | `sketch5-clock-breadth-2026-10-27` |
| Checked auxiliary recovery on that broad model | 13.5 | 13 / 1 / 10 | `sketch5-aux-recovery-2026-10-27` |
| Anytime policy retention + 4,096 settings | 13 | 12 / 2 / 10 | `sketch5-anytime-screen-2026-10-27` |
| Upward adaptive timing + anytime + 4,096 settings | 12 | 12 / 0 / 12 | `sketch5-adaptive-time-screen-2026-10-27` |

Read each directory's screen summary, progress and/or completion review. Exact
flags and gates are in [plans](../benchmarks/plans). The sharded [evidence archive](artifacts.md)
contains the fetched records and replay files. Earlier Mac studies are covered by
[dated reports](README.md); their results are never pooled with this table.

## What the diagnostics taught us

- **More modeled boards can retain reality without improving the search roots.**
  The modeled-belief diagnostic increased conditional true-state retention from
  34.37% to 60.19%, but the root inclusion gain versus its capacity control was only
  0.54 percentage points with an interval crossing zero. A tight-cap timing gate
  also failed. That diagnostic did not authorize strength games.
- **Better move prediction is insufficient on its own.** The opponent model
  reduced move negative log-likelihood by 12.6%, but its root-inclusion comparison
  with a uniform tracker was inconclusive. No strength games followed that gate.
- **Belief loss and search interruption are different failures.** The broad-search
  screen had 250 fallback decisions; 248 were associated with no valid main pool.
  Anytime search cannot publish a belief-grounded policy when support is absent.
- **Recovery mechanisms can work without demonstrating stronger play.** Checked
  auxiliary recovery resumed search seven times, but scored 13.5/24. Incremental
  recovery had no normal-clock recoveries in its 13/24 screen. Preserve both facts.
- **Longer computation is not automatically useful computation.** The upward
  timing candidate used a median 3.85 seconds in search on its screen decisions,
  yet finished 12/24. This is evidence about that candidate and budget, not proof
  that more compute or deeper Stockfish is universally harmful.
- **The learned attacker pilot did not learn a decisive improvement.** After 128
  training games and 16 updates, its logged policy stayed near the initial 80/20
  exploration prior; the full-budget screen scored 9.5/24. Training scores and
  short-clock safety wins must not be reported as tournament gains.

Coverage/value and retry-extension studies also failed their prescribed gates.
Restart-based recovery failed its mechanism diagnostic. Their negative records
remain archived, including the exact-capture study with only five reproducible
50 ms failures where twelve were required. Do not reinterpret these as passed
studies or silently rerun their seeds.

## Holds and next decisions

- Research and scouting automations are paused.
- The user-stopped 128-root confirmation remains incomplete and stopped.
- The requested auxiliary-recovery 100-game extension was put on hold before
  dispatch; the preceding 13.5/24 screen remains a failed screen.
- The standalone attacker V2 was intentionally stopped when work switched to an
  incumbent-based residual attacker. Preserve its partial training artifacts.
- Current priority: finish exact/backlog screens and inspect private-history loss
  mechanisms. A qualifying arm still needs a separate fresh confirmation protocol,
  replication and other opponents. If neither qualifies, record the failure before
  designing another bounded hypothesis.

The [architecture guide](architecture.md) explains the unchanged incumbent.
The [benchmark guide](../benchmarks/README.md) defines the advancement standard.
