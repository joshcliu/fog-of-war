# Why the belief-preservation candidates did not improve

Recorded-result cutoff: **2026-10-28 01:27 UTC** (October 27, New York).
Exact has completed all 24 games; backlog has 22 completed games and its final
pair is running. Neither can reach the preregistered 15-point advancement gate.
This is an analysis of the two independent storage experiments, not of the
earlier 4096-board/adaptive-time/anytime combination.

| Arm | Points | W / D / L | Fallback decisions | Opponent fallback decisions |
| --- | ---: | --- | ---: | ---: |
| Exact | 10.5 / 24 | 10 / 1 / 13 | 232 / 859 (27.0%) | 72 / 858 (8.4%) |
| Backlog, partial | 11 / 22 | 10 / 2 / 10 | 77 / 883 (8.7%) | 54 / 883 (6.1%) |

No recorded forfeits or clock anomalies in these completed games. Both candidates
use the same frozen Linux opponent, 180+2 clocks, one-second search-loop setting
and 256-root target. Search reuse can retain additional roots, so 256 is not a
strict bound on the logged root count. No other experimental features are stacked.
The arms use different seeds and their scores are not a direct head-to-head test.

## 1. Exact tracking has an absorbing capacity stall

**13 of 24 games hit the million-successor cap. In every one, enumeration made
zero further progress and every subsequent decision was fallback.**

In `ExactSupport::advance`, the full `next` vector causes an immediate return
before advancing the child cursor. The following call encounters the same
unconsumed child and the same full vector. Meanwhile, `publish` requires every
pending private operation to be finished. New observations accumulate behind the
blocked operation rather than filtering its successors. This preserves stored
support, but prevents it from becoming usable current support.

That is a limitation of our capped breadth-first adaptation. It does not establish
that complete support is intrinsically weaker, or that the paper's implementation
has this problem. The stall was explicitly allowed by this protocol; the games
show why it is unacceptable as a long-lived playing state.

Concrete case: **81803, White**.

- On move 11, search still has 181,352 compatible positions.
- On move 12, successor storage fills. The generated-transition counter stops
  at 27,518,195 and never advances again.
- All remaining 12 decisions are fallback. After the first blocked call, belief
  updates return in microseconds instead of using the available allowance.
- On move 23, `Kg1xh1` captures a visible queen, but the king is capturable by a
  hidden bishop on a8. The bishop was unknown in White's preceding private view.
  White still has **203.5 seconds** when choosing the move.

[View the last decision from White's perspective](http://127.0.0.1:7980/?game=results%2Fsketch5-belief-preservation-2026-10-27%2Fmatches%2Fscreen-exact-81803%2Fgame%2F81803-white.json&ply=44&view=white).
Use ply 22 to inspect the first stall. Another example, 81809 Black, stays blocked
for 17 decisions and loses with 212.9 seconds remaining.

The cap-hit games scored 3/13, versus 7.5/11 for the others. This grouping is
descriptive: difficult positions can both cause a stall and increase the chance
of losing. It is not a measured counterfactual benefit from removing the cap.
Nevertheless, the code and constant progress counters directly establish the
stall itself. Merely allocating more seconds cannot advance that same full vector.

## 2. Backlog preserves alternatives but can reach them too late

Backlog avoids the capacity stall: there were **zero capacity-blocked decisions**.
It preserves unvisited parents and replays branches to the current private-history
endpoint. But the path to that endpoint can expand enormously, particularly once
the small active set has disappeared.

Concrete case: **82008, White**.

- Move 13 has 18 usable positions.
- From moves 14 through 32, it makes **19 consecutive fallback decisions**.
- Over those decisions it spends **47.98 seconds** on belief processing and
  checks another **322.9 million candidate transitions**, without finding a new
  usable current position. These are transition checks, not distinct boards.
- The oldest deferred work grows from 27 to 81 private operations behind the
  current endpoint. One turn normally adds several operations; this is not a
  count of chess moves.
- On move 32 it plays `h4h5`, leaving its king on g1 exposed to a hidden rook on
  g4. The rook is outside White's current visibility. The bank is still 178.4s.

[View that decision](http://127.0.0.1:7980/?game=results%2Fsketch5-belief-preservation-2026-10-27%2Fmatches%2Fscreen-backlog-82008%2Fgame%2F82008-white.json&ply=62&view=white).

The useful comparison is **82001, White**, a win: after two fallback decisions,
backlog emits two current boards on move 17 and search resumes. Recovery therefore
works on some histories. The problem is that its scheduling and enumeration cost
do not provide predictable time to the next usable board. The final screen score
must judge the whole policy, including those long unsuccessful recovery episodes.

## 3. A working belief is necessary, but does not eliminate tactical errors

Ten of exact's thirteen losses end on fallback. Six of backlog's ten observed
losses do too. In this sample, **all fallback decisions occur before current
support is published**; none are caused by an interrupted search after publishing
current support. A larger search-time allowance alone does not address those cases.

There are also losses with search functioning. In **81802, White**, no fallback
occurs anywhere in the game. On move 40, the tracker publishes 1,650 current
positions and search uses 256 roots. It chooses `Kh1g2`, where a hidden queen on f1
can capture the king. White had recently seen the queen on e1 and just lost its
bishop on f1, so the private history contains relevant evidence even though the
queen's current square is fogged.

[Inspect the private view before that move](http://127.0.0.1:7980/?game=results%2Fsketch5-belief-preservation-2026-10-27%2Fmatches%2Fscreen-exact-81802%2Fgame%2F81802-white.json&ply=78&view=white).

This does **not** prove a Stockfish error or that the dangerous world was excluded
from the roots. The logs do not contain full root identities, per-world action
values or their probability mass. Those are needed to separate sampling,
weighting, imperfect-information tradeoffs and shallow search. Exact 81811 Black
also loses with a current belief of only 37 positions and 38 logged reused/fresh
roots; blaming every loss on too few root boards would be unsupported.

The fallback scorer explains why tracking failures are costly: it uses visible
pieces, capture value, small positional bonuses, repetition penalties and an
attack check on the observation-derived board. It cannot penalize a rook or bishop
which is not represented on that board. In each inspected losing final decision,
the actual killer was hidden beforehand. That observation does not mean every
loss was avoidable from the information available.

## What to change next

The first target should be **time to a usable, current belief**, not total stored
boards. A bounded next design should preserve deferred alternatives while allowing
completed current-history descendants to feed search before a whole breadth-first
wave finishes. Backlog already has the endpoint publication property; its next
question is how to share work across deferred parents instead of allowing one
branch family to consume the entire allowance.

Before another strength screen, use new long private-history diagnostics that
exercise midgame depletion and cap pressure. Measure continuous fallback streaks,
time to first current board, branch diversity, and actual current/root coverage
in a post-inference oracle audit. The prior correctness gate covered only six
plies per stream; it did not establish midgame availability. Add root/action-value
traces for selected non-fallback tactical failures so evaluator changes can be
motivated by evidence rather than guesses.

No candidate was changed or launched during this analysis. The remaining pair
continues unchanged. Defaults, frozen artifacts, paused automations and earlier
negative results remain intact.

## Evidence and limitations

All 46 completed games were indexed; ten selected games were examined in detail,
including two wins. Recorded moves were replayed with the official referee and
checked against every stored board. Candidate metric rows were aligned with their
pre-decision private view and executed move. Referee truth was used only after the
recorded decision to identify the actual attack, never to choose a bot move.

Evidence under `results/sketch5-belief-preservation-2026-10-27/`:

- `game-analysis-index.json`: all-game counts, cap episodes and logged provenance.
- `analysis/inspect_games.py`: read-only replay indexing script; rerunning refreshes
  the index from available completed pairs.
- `analysis/selected-private-history-cases.txt`: detailed transition/visibility
  records for the ten reviewed cases.
- Per-pair `clock-audit.json`, `tracking-audit.json`, `game/config.json`,
  `game/summary.json`, metrics and private replays.

Logged candidate SHA256 is
`43436714e81aca9a10a6534448b34e20a1b71b0bd30682252fc7998715013aa4`;
opponent SHA256 is
`e074df967e2a45e01b5ae4ee5f2be96053aa36e1a6140a9191ecc900747f7e6f`.
All completed-pair configs agree on those identities and clock/search budgets.
The current protocol hash matches the running study's recorded hash. These are
logged provenance checks; this analysis did not rebuild or execute an engine.
See the [protocol](../benchmarks/plans/sketch5-belief-preservation-2026-10-27.json)
and [implementation limits](belief-preservation-implementation-2026-10-27.md).
