# What the 60 v1 games actually show

This covers exactly the requested first 20 games against the frozen Linux
incumbent, all 20 against auxiliary recovery, and all 20 against earlier Misty.
The already-underway 21st incumbent draw remains separate. No new games or bot
executions were performed for this review, and the frozen candidate is unchanged.

## Coverage and limits

Previously, all games received protocol, clock, legal-action, telemetry and
provenance audits. Detailed mechanism analysis focused on selected cases; that
was not an equally deep tactical review of all 60 games.

The new [saved-data review](../results/misty-v1-sixty-review-2026-11-03/review-v1.json)
checks all 2,284 candidate decisions against the raw metrics, wire observations,
returned moves and replay frames. Every sampled search root is checked against
the player's visible squares. It inventories every loss, draw, emergency episode
and terminal risk table, including the last eight candidate decisions of every
non-win. The [script](../scripts/review_misty_v1_sixty.py) reproduces this inventory
without starting an engine. Targeted source and private-geometry checks explain
the concrete cases below.

This does not establish the earliest decisive mistake or a winning alternative
for every game. Referee boards are used only in explicitly labelled postgame
checks. Sampled risk counts are not calibrated real-world probabilities, and a
one-move escape is not a counterfactual win.

| Opponent | Points | W/D/L | Forfeits |
| --- | ---: | ---: | ---: |
| Frozen Linux incumbent | 16/20 | 15/2/3 | 0 |
| Auxiliary recovery | 10.5/20 | 10/1/9 | 0 |
| Earlier Misty | 12/20 | 11/2/7 | 0 |

## 1. Emergency decisions discard useful private information

There were 81 candidate emergencies in 11 games. Those games scored 1/11
(one win, ten losses). The other 49 scored 37.5/49, with nine losses. This is an
association with difficult positions, not an estimate of how many games a repair
would save. Seven of the 19 losses ended on an emergency; three other losses
recovered search after an earlier emergency.

The controller's emergency action is literally
`min(legal, key=lambda m: m.uci())`. It is a legal-output safeguard, not a chess
policy: it does not prioritize visible king captures, respond to visible attacks,
or value promotion pieces.

- **Auxiliary 1642109 White, ply 30:** the private observation shows an enemy rook
  on e1 and our king on g1. The bot chooses `a3a4`. The clear e1–f1–g1 attack is
  visible; `Qxe1` (`d1e1`) or `Bf1` (`d3f1`) removes that immediate threat using
  private information alone. The postgame board confirms both survive one move.
- **Parent 1643102 White, ply 80:** the emergency policy plays `a7a8b`, because
  bishop promotion sorts before queen promotion. This is not evidence that bishop
  promotion is tactically justified.
- **Parent 1643104 White, ply 96:** it ignores a visible rook on h1 and moves a
  bishop. Capturing that rook looks better from visible information, but the
  actual hidden board supplies another attack: no legal action survives one ply.
  This case must not be counted as a saved game.

The [private-geometry evidence](../results/misty-v1-sixty-review-2026-11-03/selected-private-geometries-v1.json)
separates visible facts from the postgame checks.

**Bounded repair:** replace lexicographic selection only when the normal search
cannot supply a move. First take a visible enemy king. Otherwise exclude moves
that leave our king provably capturable by a visible piece when alternatives
exist; a slider's path must be known clear to call the attack certain. Then rank
remaining actions with explicit capture, promotion and mobility criteria. Unknown
squares must remain uncertain, and no synthetic board should be labelled exact.
Test legal-action preservation, visible threat handling and deterministic budget
bounds on all logged emergency turns before fresh safety and strength games.
This repair has not yet been implemented or tested as a candidate.

## 2. The commit guards sometimes disagree and undo a better choice

Across all 60 games, 11 upstream guard changes increased king-loss counts on the
same completed independent risk table. The final king guard reversed six; five
survived in three games. The material check reduced risk 91 times on that table,
so deleting the guards wholesale is not justified.

**Parent 1643110 White, ply 120:** search/material checking selects `a7a8q`.
The catastrophe guard changes it to `h2g1`. The independent table assigns the
promotion 48/1,000 losing worlds and the king move 293/1,000; recorded search
values are approximately -0.430 and -0.835 respectively. The king move loses
immediately to a hidden queen. The postgame board confirms promotion avoids that
immediate loss, without proving it would win the game.

The final king guard only overrides positive risk when a zero-risk alternative
lies within its 0.2 value band. It does not resolve this positive-versus-positive
disagreement. The upstream guards and the independent table sample different
worlds, explaining why their rankings can differ.

**Bounded repair:** retain the complete risk table and the previously completed
move through the commit chain. Add final arbitration that rejects an override
when it has both higher king-loss count and no better recorded search value on
that table, unless it captures the enemy king immediately. Require common
current-snapshot identity, fully supported legal actions and complete values;
preserve the prior completed move on timeout. This is a testable consistency rule,
not a claim that the table estimates true risk perfectly. It would reject four
of the five surviving risk-increasing changes in these logs, including the
promotion example. New games remain necessary. See the
[all-game guard inventory](../results/misty-v1-sixty-review-2026-11-03/guard-conflicts-v1.json).

Do not simply force zero-risk choices everywhere: only four decisions in the
entire set accepted sampled positive risk while a sampled zero-risk alternative
existed, and two of those occurred in games we won. Those alternatives all fell
outside the current value band. Tuning that band from the losing example alone
would overstate what the evidence supports.

## 3. Exhaustion has two different causes

Of the 81 emergencies, **55 were unfinished-empty** and **26 completed-empty**.
Unfinished-empty decisions generally stopped after about one second of belief
work while leaving roughly 3–4 seconds of the turn allowance unused. The existing
idle-budget experiment addresses that scheduling gap. In a separate cohort it
scored 19/24 against the incumbent and 15/24 against its parent, and produced
seven recoveries. Its parent confidence interval includes 50%; the apparent
strength gain cannot be attributed conclusively to those recoveries.

Completed-empty means no remaining queued work or current compatible outputs.
Waiting longer on the same exhausted structure cannot regenerate discarded
possibilities. All 11 emergency games had earlier truncation, but that association
does not locate every individual loss of support. One case is established:
**Parent 1643105 White** retained the actual position through ply 18, lost it at
the first 262,144-board output truncation at ply 20, and reached zero boards at
ply 38. It then made 23 emergencies. The separate rules audit passed 6,478
one-ply successor checks, so the tested failure is retention, not rejection of
those legal transitions.

**Research repair:** keep an independently retained set of historical continuations
or checkpoints with bounded resumable replay, rather than deriving every backup
from the same already-pruned set. A recovered board must match the full subsequent
private observation/own-move suffix before entering the current search. Compare
recovery coverage and latency under the same memory/turn budget before games.
This is a larger research problem, not a guaranteed quick patch: the earlier
backup-recovery prototype failed its validity gate and must not be silently
re-enabled. See the [retention locator](submission-v1-short-evaluation-2026-11-03.md)
and [idle-budget results](misty-idle-budget-results-2026-11-03.md).

## 4. Healthy-belief losses often require earlier tactical improvement

Twelve losses ended with an actual searched decision. In 11, every legal action
in the completed risk table had positive sampled risk; eight chose the minimum.
Eight of those 12 endings had already lost every non-pawn piece other than the
king. A terminal guard cannot repair all of the preceding material deterioration.

Two short losses feature the hidden queen on a5 after an e4/d5 exchange. In
Auxiliary 1642101 White, all eight current boards were searched, including the
actual one, and every action had some immediate king risk. This directly argues
against treating every loss as insufficient particle count. Earlier queen-aware
tactics or a better policy over the hidden alternatives is the relevant question.

The pending descendant-search ablation targets earlier tactical reach, with
unchanged roots and node/time limits. Local mechanism and interruption checks
passed, but deeper expansion hit the node cap after 256 iterations versus
352–384 for its parent. It is not yet known whether that tradeoff improves play.
It also cannot fix an empty belief or an alphabetical emergency action.

All five draws were threefold repetitions. Two ended with only a king and pawns;
the other three retained a rook. Some had positive model values, but that is not
proof of a missed forced win. Repetition handling deserves a later bounded study,
after the concrete decision-policy flaws above.

## Recommended order

1. Test the private-information emergency policy as one isolated change.
2. Test final guard arbitration separately against the same frozen parent.
3. Continue the independently registered descendant-search validation when Linux
   capacity returns; do not bundle the two repairs into that candidate.
4. Combine only changes supported by their own results, then evaluate the
   combination with fresh balanced-color games and multiple opponents.

The retained-belief recovery design remains a separate research track. No patch,
new strength batch, promotion or upload is implied by this analysis.

## Per-game inventory

All 60 rows below link to the saved replay. Terminal descriptions classify the
recorded final decision, not the sole cause of the result. Detailed private
observations and last-eight-decision windows are in the JSON review.

| Opponent | Seed / color | Result | Plies | Emergencies | Final loss category |
| --- | --- | --- | ---: | ---: | --- |
| incumbent | [1592101 black](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592101-black/game/1592101-black.json) | W | 69 | 0 | — |
| incumbent | [1592101 white](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592101-white/game/1592101-white.json) | L | 107 | 0 | All sampled risky; above minimum |
| incumbent | [1592102 black](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592102-black/game/1592102-black.json) | W | 121 | 0 | — |
| incumbent | [1592102 white](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592102-white/game/1592102-white.json) | L | 9 | 0 | All sampled risky; minimum chosen |
| incumbent | [1592103 black](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592103-black/game/1592103-black.json) | W | 39 | 0 | — |
| incumbent | [1592103 white](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592103-white/game/1592103-white.json) | W | 52 | 0 | — |
| incumbent | [1592104 black](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592104-black/game/1592104-black.json) | W | 83 | 0 | — |
| incumbent | [1592104 white](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592104-white/game/1592104-white.json) | W | 44 | 0 | — |
| incumbent | [1592105 black](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592105-black/game/1592105-black.json) | W | 51 | 0 | — |
| incumbent | [1592105 white](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592105-white/game/1592105-white.json) | W | 96 | 0 | — |
| incumbent | [1592106 black](../results/sketch5-misty-resolve-confirmation-thp-2026-11-02-v1/matches/confirmation-1592106-black/game/1592106-black.json) | W | 43 | 0 | — |
| incumbent | [1592106 white](../results/sketch5-misty-confirmation-continuation-2026-11-02-v1/matches/confirmation-1592106-white/game/1592106-white.json) | W | 48 | 0 | — |
| incumbent | [1592107 black](../results/sketch5-misty-confirmation-continuation-2026-11-02-v1/matches/confirmation-1592107-black/game/1592107-black.json) | W | 49 | 0 | — |
| incumbent | [1592107 white](../results/sketch5-misty-confirmation-continuation-2026-11-02-v1/matches/confirmation-1592107-white/game/1592107-white.json) | W | 80 | 0 | — |
| incumbent | [1592108 black](../results/sketch5-misty-confirmation-segment2-2026-11-02-v1/matches/confirmation-1592108-black/game/1592108-black.json) | W | 39 | 0 | — |
| incumbent | [1592108 white](../results/sketch5-misty-confirmation-segment2-2026-11-02-v1/matches/confirmation-1592108-white/game/1592108-white.json) | D | 121 | 0 | — |
| incumbent | [1592109 black](../results/sketch5-misty-confirmation-segment2-2026-11-02-v1/matches/confirmation-1592109-black/game/1592109-black.json) | W | 77 | 0 | — |
| incumbent | [1592109 white](../results/sketch5-misty-confirmation-segment2-2026-11-02-v1/matches/confirmation-1592109-white/game/1592109-white.json) | L | 87 | 0 | All sampled risky; minimum chosen |
| incumbent | [1592110 black](../results/sketch5-misty-confirmation-segment2-2026-11-02-v1/matches/confirmation-1592110-black/game/1592110-black.json) | D | 92 | 0 | — |
| incumbent | [1592110 white](../results/sketch5-misty-confirmation-segment2-2026-11-02-v1/matches/confirmation-1592110-white/game/1592110-white.json) | W | 16 | 0 | — |
| auxiliary | [1642101 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642101-black/game/1642101-black.json) | W | 89 | 0 | — |
| auxiliary | [1642101 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642101-white/game/1642101-white.json) | L | 7 | 0 | All sampled risky; minimum chosen |
| auxiliary | [1642102 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642102-black/game/1642102-black.json) | D | 134 | 0 | — |
| auxiliary | [1642102 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642102-white/game/1642102-white.json) | W | 90 | 0 | — |
| auxiliary | [1642103 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642103-black/game/1642103-black.json) | L | 68 | 3 | All sampled risky; minimum chosen |
| auxiliary | [1642103 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642103-white/game/1642103-white.json) | W | 108 | 0 | — |
| auxiliary | [1642104 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642104-black/game/1642104-black.json) | W | 93 | 0 | — |
| auxiliary | [1642104 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642104-white/game/1642104-white.json) | L | 59 | 0 | All sampled risky; minimum chosen |
| auxiliary | [1642105 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642105-black/game/1642105-black.json) | L | 130 | 0 | All sampled risky; above minimum |
| auxiliary | [1642105 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642105-white/game/1642105-white.json) | W | 62 | 1 | — |
| auxiliary | [1642106 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642106-black/game/1642106-black.json) | L | 62 | 20 | Emergency: unfinished enumeration |
| auxiliary | [1642106 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642106-white/game/1642106-white.json) | W | 66 | 0 | — |
| auxiliary | [1642107 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642107-black/game/1642107-black.json) | L | 50 | 6 | Emergency: unfinished enumeration |
| auxiliary | [1642107 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642107-white/game/1642107-white.json) | W | 116 | 0 | — |
| auxiliary | [1642108 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642108-black/game/1642108-black.json) | W | 71 | 0 | — |
| auxiliary | [1642108 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642108-white/game/1642108-white.json) | W | 50 | 0 | — |
| auxiliary | [1642109 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642109-black/game/1642109-black.json) | L | 88 | 14 | Emergency: unfinished enumeration |
| auxiliary | [1642109 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642109-white/game/1642109-white.json) | L | 31 | 3 | Emergency: unfinished enumeration |
| auxiliary | [1642110 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642110-black/game/1642110-black.json) | W | 59 | 0 | — |
| auxiliary | [1642110 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-auxiliary-1642110-white/game/1642110-white.json) | L | 91 | 2 | All sampled risky; minimum chosen |
| parent | [1643101 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643101-black/game/1643101-black.json) | W | 83 | 0 | — |
| parent | [1643101 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643101-white/game/1643101-white.json) | W | 88 | 0 | — |
| parent | [1643102 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643102-black/game/1643102-black.json) | L | 72 | 2 | Sampled zero-risk alternative rejected |
| parent | [1643102 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643102-white/game/1643102-white.json) | L | 85 | 6 | Emergency: completed empty |
| parent | [1643103 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643103-black/game/1643103-black.json) | W | 83 | 0 | — |
| parent | [1643103 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643103-white/game/1643103-white.json) | W | 102 | 0 | — |
| parent | [1643104 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643104-black/game/1643104-black.json) | W | 97 | 0 | — |
| parent | [1643104 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643104-white/game/1643104-white.json) | L | 97 | 1 | Emergency: unfinished enumeration |
| parent | [1643105 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643105-black/game/1643105-black.json) | D | 124 | 0 | — |
| parent | [1643105 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643105-white/game/1643105-white.json) | L | 83 | 23 | Emergency: completed empty |
| parent | [1643106 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643106-black/game/1643106-black.json) | W | 95 | 0 | — |
| parent | [1643106 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643106-white/game/1643106-white.json) | D | 103 | 0 | — |
| parent | [1643107 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643107-black/game/1643107-black.json) | L | 64 | 0 | All sampled risky; minimum chosen |
| parent | [1643107 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643107-white/game/1643107-white.json) | W | 88 | 0 | — |
| parent | [1643108 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643108-black/game/1643108-black.json) | W | 83 | 0 | — |
| parent | [1643108 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643108-white/game/1643108-white.json) | W | 62 | 0 | — |
| parent | [1643109 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643109-black/game/1643109-black.json) | L | 70 | 0 | All sampled risky; minimum chosen |
| parent | [1643109 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643109-white/game/1643109-white.json) | W | 42 | 0 | — |
| parent | [1643110 black](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643110-black/game/1643110-black.json) | W | 85 | 0 | — |
| parent | [1643110 white](../results/sketch5-misty-v1-opponents-2026-11-03-v1/matches/screen-parent-1643110-white/game/1643110-white.json) | L | 121 | 0 | All sampled risky; above minimum |
