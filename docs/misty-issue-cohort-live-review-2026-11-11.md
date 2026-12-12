# Misty issue cohort: early closed-game review

## Eight newer games: guard changes and represented threats

The fixed ledger window 30–37 (eight games, all outcomes included) is recorded in
`results/misty-issue-cohort-development-notes-2026-11-11-v1.json` with replay and
telemetry hashes. This passive development review ran no bots. The additional
independent aggregate audit is queued separately; these notes do not replace it.

- **B White 82810007, input 58:** the material guard changed the searched
  `Qf3-c6` to `g2-g3`; the catastrophe guard then changed that to `Qf3-g4`.
  The actual continuation was `Rd4xg4, h3xg4`: a queen for a rook, losing four
  material points. All 24 retained worlds were search roots and one matched
  the actual piece placement. The rook at d4 appeared in that one root; this
  is a low-frequency represented threat, not an absent-root-only explanation.
  No alternative continuation has been played or certified superior.
- **B Black 82810006, input 33:** the material guard changed `Qd7-c6` to
  `Be7-d6`, followed by hidden `Bf4xd6`. That bishop origin occurred in 31 of
  32 search roots, with the intervening e5 square empty in 29. The attempted
  depth-four refresh included the bishop move but discarded its incomplete
  batch. These are postselected geometry counts, not a new legal-reply audit
  or a probability estimate. Other threats and compensation still matter.
- **A Black 82810006, input 49:** `Qa4xb5` took a pawn and allowed the already
  visible `Be2xb5`. Every saved root had that bishop and a clear intervening
  ray. Both optional commit scans were incomplete. Black was twelve material
  points ahead beforehand and ultimately won, illustrating why a material-loss
  event cannot automatically be labeled a losing decision.
- **A+B White 82810006:** one emergency at input 22 was followed by resumed
  search at 24. The later knight loss at 60 and rook exchange loss at 80
  happened during search with large partial beliefs. The completed tactical
  refresh included the rook capture at 80. This game did not remain on fallback
  after its first temporary empty output.

The inspected Python guard source hashes identically to the frozen Linux
parent's manifest. Successive guards use different material thresholds and
selection rules; the later guard is allowed to replace the earlier guard's
choice. That is an explicit policy interaction, not by itself a newly proven
implementation bug. The older [120-game reply review](material-reply-coverage-2026-11-07.md)
already found represented damaging replies in both losses and wins, and a
blanket threshold change failed its separate safety gate. These examples do
not reopen that failed experiment or justify another unqualified veto.

The useful distinction for the next learned component is therefore whether
better opponent prediction changes the weighting of represented continuations.
It cannot repair missing support, and it must be evaluated through the complete
search and commit pipeline rather than judged by one preferred raw search move.

## 14:36 UTC: 34 closed games and a bare-king repetition

The authenticated fetch verified PID 797412 still running. Partial scores are
**A 2/11, B 6/12, A+B 5.5/11**, with zero forfeits. Each closed game has its
worker audit; the additional independent aggregate review still covers 30 games.
Do not mistake that difference in audit scope for four failed games.

A fixed retrospective scan of the first 32 Linux cohort games and all eight
Mac sampler safety games found three games reaching a bare-king position,
including one draw. This is a descriptive sample, not pooled strength evidence
or a tournament-wide frequency estimate. The full evidence and hashes are in
`results/misty-bare-king-incidence-review-2026-11-11.json`; the passive reader is
`benchmarks/misty_issue_combination/bare_king_review.py` and makes no engine calls.

In `ab-screen-82810005-black`, the frozen White parent had a rook and three
pawns against Black's lone king after ply 97. It drew by repetition at ply 112.
Its final seven decisions all used search with 14–24 current retained worlds;
the retained enumeration completed, but earlier truncation prevents calling
this the full compatible set. All material, catastrophe and king guards
completed and left each selected action unchanged. After `Ke4-d5` and
`Ra2-g2-a2`, the rook repeated `a2-a3-a2-a3-a2`. Selected action values stayed
around 0.88–0.90. This is concrete evidence that repetition can arise in search
with a nonempty belief, independently of fallback or a guard override.

It resembles the flat-endgame-evaluation case described in
[Misty issue 9](https://github.com/brianhliou/misty/issues/9). Neither positive
values nor material advantage proves a forced win in Fog of War, and the true
bare-king condition was identified after play, not supplied to the controller.
A faithful conversion experiment would need a private certificate of remaining
material, official repetition rules and a belief-level policy; adding a generic
distance bonus or assuming the king's true square would not establish that.
Given only one such draw in this sample, it is not the sole near-term priority.

## Thirty-game independent review; 31 fetched games

`results/misty-issue-cohort-closed-review-2026-11-11-16.json` passed for all
30 then-closed games, with totals **A 1/10, B 5.5/10, A+B 5/10**. No engine calls
or selection occurred. A subsequent 14:22 UTC fetch verified the worker live
and added one A+B draw: **5.5/11**. The other arms remained at ten games each.
That newest game has the worker's per-game audit but is outside the independent
30-game review. No forfeits or source changes are reported. Complete the frozen
screens before selecting a candidate.

## Twenty-eight-game snapshot (fetched 13:57 UTC)

The running worker has closed 28 games: **A 1/10, B 5/9, A+B 4.5/9** points.
Its per-game audits report zero forfeits; the additional independent closed-game
review is queued behind the separate local safety job. The last completed
independent review below covers 25 games, so these audit scopes are distinct.
No running candidate, schedule, binary or flag changed.

Three new games were read from both private telemetry and post-decision replay:

- **A+B White 82810005, win at 186 plies:** neither player used emergency.
  Promotion to a second queen at ply 175 increased the material lead to eighteen
  points. The last candidate decision, Qg8xe6 at ply 185, had four complete,
  untruncated worlds and zero measured immediate king danger for every legal
  action. The parent then chose Ka6-a5 from an unfinished, truncated belief;
  its independent 1,000-world scan measured 115 dangerous worlds for that move,
  the minimum among its choices. The conversion is useful evidence of play,
  but does not isolate a causal A+B benefit.
- **A White 82810005, loss at 143 plies:** all 72 decisions searched. Many earlier
  apparent major-piece losses were exchanges, so raw capture counts overstate
  mistakes. Later Qf7-f5 at ply 117 lost the queen to a privately hidden Qd3;
  the current output had 53,736 worlds, but enumeration was incomplete and
  truncated. Both optional commit scans were incomplete. At the final decision,
  a hidden second promotion preceded Kg1-f1; the guard measured 180/1,000 danger
  for that choice, versus 88/1,000 for Kg1-g2, with no zero-risk action. The bot
  was already ten material points behind. This is not an exhaustion loss or a
  claim that the lower-risk move would win.
- **A Black 82810005, loss at 72 plies:** all 36 decisions searched. Qd7xd1 and
  the following Be2xd1 were a queen exchange, not a free queen blunder. The
  final a7-a5 left the king exposed to a hidden Rc5. The current belief was
  complete and untruncated with 1,951 worlds; its 1,000-world guard reported
  at least 235 dangerous worlds for every legal move. Black was seven points
  behind. This ending does not establish an omitted safe escape.

### Descriptive budget accounting

Across these 28 closed games, searched turns use the following mean fraction of
their allotted budget; unfinished optional commit scans are counted separately.

| Arm | Candidate budget used | Parent budget used | Candidate unfinished scans | Parent unfinished scans |
| --- | ---: | ---: | ---: | ---: |
| A | 98.7% | 69.5% | 277/425 | 114/445 |
| B | 73.1% | 65.0% | 68/441 | 96/462 |
| A+B | 98.2% | 68.5% | 226/412 | 86/420 |

The growth arms also have smaller median clock banks. Their search uses nearly
all available time while their parents often stop earlier. Source inspection
confirms the same 150 ms maximum final reserve; an earlier search stop can leave
more time before the whole-turn commit deadline. This is a plausible allocation
tradeoff, not a controlled causal result: the bots reach different positions,
belief sizes and game lengths. Candidate emergency counts remain A 25, B 21,
A+B 9, with zero for parents. An unchanged sampler can be evaluated separately
without reopening the already-failed larger-time variants.

Accounting script: `benchmarks/misty_issue_combination/budget_review.py`.
Evidence: `results/misty-issue-cohort-budget-review-2026-11-11-1.json`, including
every game summary and the 56 source-telemetry hashes. This analysis ran no bots
and changed no gate or parameter.

## Twenty-five-game snapshot (fetched 13:37 UTC)

All 25 closed games and 2,261 decisions passed independent review. Partial points
are **A 1/8, B 5/9, A+B 3.5/8**, with zero forfeits, 55 candidate emergency
decisions and none for the parent. The live worker is unchanged; no candidate
is selected.

- **A White 82810004, loss at 87 plies:** no emergency decisions occurred.
  Several apparent losses were trades: Rd1xd8 at ply 67 captured a rook and was
  recaptured by the hidden queen. The decisive later sequence was Qe5xd5 at
  ply 83, taking a visible bishop but losing the queen to hidden Qd8. The belief
  was complete with 143 worlds; both commit scans were incomplete. At the final
  decision the bot had 76 exact worlds and was thirteen material points behind;
  its chosen Kh2-g1 shared the minimum measured danger of 8/76 with Kh2-h3.
  This was a material/evaluation failure before terminal danger, not belief
  exhaustion or a claim that the other king move would win.
- **B White 82810005, draw at 153 plies:** neither side used emergency.
  At ply 25 Qd2xd4 captured a visible knight, then hidden Bg7xd4 took the queen;
  Nf3xd4 recaptured the bishop. The complete belief had 109 worlds. The depth-4
  refresh completed 128 leaf updates over four actions, including Nf3xd4 but
  excluding the eventual Qd2xd4. Both commit guards completed and retained
  the queen capture. This illustrates the limited action coverage of a single
  early refresh; it does not establish a corrected move or causal remedy.
  Later material exchanges reduced the board to two kings and blocked h-pawns;
  the eventual repetition was materially even. Do not label every repetition
  a squandered won endgame.

Evidence: `results/misty-issue-cohort-closed-review-2026-11-11-15.json`.
The new [threat-stratified sampler](misty-threat-strata-2026-11-11.md) is separately
qualified locally and has not altered this cohort.

## Twenty-three-game snapshot (fetched 13:15 UTC)

The unchanged cohort has **A 1/7, B 4.5/8, A+B 3.5/8** points. All 23 closed
records and 2,021 decisions passed the independent audit. There are zero
forfeits, 55 candidate emergency decisions and none for the parent. These are
partial scores: finish all eligible screens before selection.

Four newly inspected games distinguish several mechanisms:

- **B Black 82810004, loss at 84 plies:** the bishop trade at ply 19 was
  recaptured and is not a lasting material loss. At 29, Nf6-g4 lost to the
  privately hidden h3 pawn. Nine temporary emergency turns followed at 31–47,
  all with zero current worlds but enumeration unfinished. The emergency rook
  move a3-a2 lost to the hidden Ra1, and Qa5-a1 lost to the hidden Rb1.
  Search resumed at 49, already nineteen material points behind. At 55 it
  returned Rb8-b2 with 5,017 current partial worlds and lost to hidden Qa3.
  Later emergency episodes brought the total to fifteen. The final deficit
  was 25 points. This combines an earlier search error, temporary backlog and
  later errors after search resumed; it is not solely permanent depletion.
- **A+B White 82810004, loss at 23 plies:** all twelve decisions used search.
  After Black's Bc5xf2, White played Ke1xf2 into hidden Qb6's diagonal. Its
  complete, untruncated 784-world belief contained this king danger in 84 worlds;
  the independent guard measured zero immediate king danger for Ke1-e2 and
  Ke1-f1. It retained Kxf2, with reported action values 0.036, -0.398 and -0.258
  respectively. Both later commit scans were incomplete. This is a concrete
  risk-versus-value/coverage case, not a fallback or proof that a safer move
  would eventually win. The actual piece placement was absent from the 32
  search roots; that absence is not a posterior probability.
- **A+B Black 82810004, win at 93 plies:** early apparent queen/bishop/knight
  losses were recaptured. The decisive conversion came through g2-g1=Q and
  Qg1-g8 while the candidate still had six exact worlds. The parent still
  searched but omitted the true piece placement from its roots. No emergency
  occurred on either side. This does not isolate a causal benefit of A+B.
- **B White 82810004, win at 114 plies:** the apparent losses at plies 26 and
  42 were recaptured. Both players kept searching throughout. White promoted
  at ply 102, then its exact-singleton endgame search found Re1-h1 at ply 112;
  Black's remaining legal move exposed its king. Black had a capped unfinished
  262,144-world belief, but did not use emergency. This is useful conversion
  evidence, not a controlled comparison proving the refresh caused the win.

Evidence: `results/misty-issue-cohort-closed-review-2026-11-11-13.json` and its
hashed replay/telemetry files. The draw-node controller work is documented
[separately](misty-certified-repetition-controller-2026-11-11.md); no new feature
was inserted into the cohort.

## Nineteen-game snapshot, November 11 at 12:59 UTC

The latest fetch verified the worker live at 12:54 UTC. All 19 closed games and
1,707 decisions passed the independent audit. Partial points are **A 1/7,
B 3.5/6, A+B 2.5/6**, with zero forfeits. Candidate emergency decisions increased
from 33 to 40; the parent still has none. The running cohort is unchanged.

A Black 82810004 lost at ply 108, seventeen material points behind. Its queen
loss after `41...Rf8-e8` preceded the first emergency: White's `Ne5xd7` took
the queen, followed by a rook recapture of the knight. The material scan had
not completed. Later seven temporary empty-output decisions occurred at plies
47, 49, 53, 55, 57, 59 and 61. They were unfinished/truncated beliefs, rather
than proof of exhaustive inconsistency. At ply 53 the emergency pawn move
allowed the visible rook on d1 to take Black's rook on d7. Search returned at
some intervening and later turns, but the earlier material damage remained.

A+B Black 82810003 lost at ply 88, fifteen points behind, with no emergency
decisions. Its early apparent bishop/knight losses at plies 19 and 43 were
recaptured. The sustained loss included the sequence at plies 57–60:
`...Rc8-d8, Rb6xc6, Qd7xc6, Qc5xc6`. At the queen recapture, c5 was hidden in
Black's private observation; the material scan did not finish and the tactical
refresh did not commit. A nonempty retained belief did not prevent the exchange.

[Independent audit](../results/misty-issue-cohort-closed-review-2026-11-11-11.json).
The separate [certified-draw native patch](misty-certified-repetition-native-2026-11-11.md)
passed its corrected V2 mechanism qualification; it is not installed in this cohort.

## Seventeen-game snapshot, November 11 at 12:42 UTC

All 17 closed games and 1,511 decisions passed the independent audit. The
partial scores are A **1/6**, B **3.5/6**, A+B **2.5/5**. Forfeits remain zero,
candidate emergency decisions 33, and parent emergency decisions zero. The
current worker remains live and is playing the next A+B Black game.

B Black 82810003 won at ply 109, seven material points ahead. A rook lost at
ply 21 was recaptured, and no emergency occurred. Its final belief contained
three exact worlds; the parent's was capped, unfinished and nonempty. The
parent's final `Ka3-a2` had royal risk in 116/1,000 guard samples. This is not
a win from parent belief exhaustion.

A Black 82810003 lost at ply 58, sixteen material points behind, without an
emergency. At ply 27 `e7-e5` allowed the hidden white knight on b5 to capture
the queen on c7. The knight's square was fogged in Black's private observation.
The material scan ran for 0.123 seconds without completing, and the later
catastrophe scan also did not complete. The independent king-risk scan found
no immediate royal exposure for that pawn move, which does not protect a queen.
At ply 33 Black then put its bishop on f5 where the visible white bishop on
d3 captured it; that material scan completed and left the move unchanged.
Its retained belief was nonempty throughout, so these require evaluation and
guard analysis rather than an empty-belief explanation alone.

[Independent audit](../results/misty-issue-cohort-closed-review-2026-11-11-10.json).
The separate [indexed repetition diagnostic](misty-indexed-repetition-2026-11-11.md)
passed on the earlier 15-game development snapshot; it changes no current game.

## Fifteen-game snapshot, November 11 at 12:29 UTC

The next two closed games bring A to **1/5**, B to **2.5/5**, and A+B to
**2.5/5**. All 15 games and 1,344 decisions passed the independent audit;
candidate emergencies remain 33, parent emergencies zero, and forfeits zero.
These partial scores do not select an arm or change the frozen cohort.

A White 82810003 lost at ply 113, four material points behind. The sustained
swing was Black's `...h2-h1=Q` after White ply 82, taking the balance from +5
to -3. There was no emergency. At the final decision its complete, untruncated
belief still had 1,332 boards; `f5-f6` had immediate royal risk in 204/1,000
guard samples. This is further evidence that keeping a nonempty belief alone
does not solve late-game play.

B White 82810003 won at ply 82, seventeen material points ahead, without
either player using an emergency. Apparent rook losses at plies 26 and 64
were recovered by follow-up captures; the latter exchange increased the
four-ply material balance from +11 to +15. Its final 15-world belief was exact.
The parent still had 70,937 complete compatible boards and searched normally.
This win therefore does not depend on parent exhaustion or a process failure.

[Independent audit](../results/misty-issue-cohort-closed-review-2026-11-11-9.json).

## Thirteen-game snapshot, November 11 at 12:16 UTC

All thirteen games and 1,149 decisions passed their independent closed-game
audit. A has 1/4 points, B 1.5/4, and A+B 2.5/5. There are zero forfeits,
33 candidate emergency decisions and none for the parent. These are partial
results from the unchanged 72-game cohort, with no candidate selected.

The four newly reviewed games add these cases:

- A White 82810002 lost at ply 115, ten material points behind, without an
  emergency. At ply 58 `Nd4-b5` removed the blocker between the hidden black
  rook on d8 and the white queen on d2. `...Rxd2` took the queen, and White
  recaptured the rook two plies later. The 56-world belief was complete and
  untruncated; one of 32 sampled search roots placed a rook on d8. The final
  material guard left the move unchanged, while the catastrophe scan was
  unfinished. This was a search/decision failure with support still present.
- A+B White 82810002 drew by repetition at ply 54 with equal material and no
  emergencies. Both retained beliefs were large but nonempty.
- B White 82810002 drew at ply 108 while seven material points ahead, with
  an exact one-board belief during the final sequence. It shuffled its rook
  d4–d6–d4 while Black shuffled its king h8–g7–h8. All three commit guards
  left the choices unchanged. The tactical refresh published successfully
  but covered other actions, and the shuffle stayed highest valued. The
  [private repetition diagnostic](misty-repetition-reply-2026-11-11.md) recognized
  the final opponent-forced draw. This does not establish a forced win from
  the position or a general benefit from banning repetitions.
- A+B White 82810003 lost at ply 133, fifteen material points behind, with
  search functioning throughout. A bishop loss at ply 24 was sustained; a
  later rook loss was recaptured. A hidden enemy promotion near ply 108
  increased the deficit. This is another loss not explained by empty-belief
  fallback alone.

[Independent audit](../results/misty-issue-cohort-closed-review-2026-11-11-8.json).
Referee material and piece-placement comparisons above are post-decision
analysis; no referee state was provided to a bot or private diagnostic.

## Nine-game snapshot, November 11 at 11:58 UTC

All nine closed games and 739 decisions passed the independent audit, with zero
forfeits. A is at 1/3, B at 1/3, and A+B at 2/3. Candidate emergencies remain
33, with none in the two newly fetched games. These are partial scores; the
frozen 72-game cohort continues unchanged.

The new A Black loss ended at ply 58 with equal material and no emergency move.
At ply 57 Black could see the white bishop on c6, but not the rook on d1. It
played `Bd7xc6`, removing the blocker from the d-file and exposing its king on
d8. Its independent guard had actually identified immediate king danger for
this action in 111/1,000 sampled worlds. Several alternatives had zero sampled
immediate risk, but much worse reported values (roughly -0.69 or lower versus
-0.11 for the recapture), and the guard left the choice unchanged. The belief
was nonempty but truncated and unfinished. This loss is therefore not an
empty-belief fallback, nor a claim that the danger detector found zero risk.
It motivates checking value/risk calibration; sample fractions are not calibrated
probabilities, and these observations alone do not justify lowering a guard threshold.

The new A+B Black win lasted 97 plies and ended 18 material points ahead.
Earlier rook and queen losses were recaptured, while the sustained swing came
from `...Bxb2` and a hidden `...a1=Q` promotion at plies 76 and 78. Both sides
continued searching throughout. At the final White decision all alternatives
except `Kg5-f6` were fatal in every sampled guard world; that chosen escape
still had 575/1,000 sampled immediate risk. It failed against the actual bishop
on e5. This is not evidence that the parent had a known safe escape.

The separate passive refresh audit includes all six closed B/A+B games. There
were 244 published refreshes; the final chosen action was among the refreshed
actions on 99 of those turns (40.6%). Published batch medians by game range
from 0.087 to 0.184 seconds. Refresh occurs after the first policy checkpoint,
so later refinement can select another action. This is not itself a bug:
lowering the values of alternatives can correctly move probability elsewhere.
The raw `policyAction` field is null throughout, so it cannot establish whether
a final guard changed a previously refreshed policy action. The first passive
report incorrectly treated null as a known absent action; it remains archived
and is superseded by report `-2`, with no bot or game rerun.

The earlier B Black king-trap loss at ply 83 illustrates the limitation:
the refresh covered `c6c5`, `e3d4`, `c6c4`, and `e3b3`, while the final move
was `f4f3`. Two sampled roots placed the enemy queen on h8, but the actual
whole-board piece placement was absent. The successful refresh transaction
does not prove the critical continuation was examined. This is a diagnostic
lead for a separately designed follow-up, not a reason to alter this screen.

Evidence: `results/misty-issue-cohort-closed-review-2026-11-11-6.json` and
`results/misty-issue-refresh-coverage-2026-11-11-2.json`. All full-board
interpretations are post-decision audits; decisions and refresh coverage use
the recorded private histories and telemetry.

## Seven-game snapshot, November 11 at 11:38 UTC

The independent audit passed all seven closed games and 584 decisions, with
zero forfeits. A is at 1 point in 2 games, B at 1 in 3, and A+B at 1 in 2.
All are partial results; the fixed 72-game cohort continues. Across these games
the candidates made 33 emergency decisions and the parent made none.

The additional two Black losses distinguish incomplete work from exhausted
retained support:

- A first had no current board at ply 23 while 262,144 old inputs remained.
  Search returned at ply 25. More temporary gaps followed. Only at ply 45 did
  the queue finish empty, after 4,731,242 dropped continuations; it was already
  nine material points behind. The game had 18 emergency decisions in total.
  Recovery might improve later choices, but cannot be credited with reversing
  the earlier searched knight and rook losses without a counterfactual test.
- B's second game lost current support for six decisions, plies 67–77, with
  unfinished queued work throughout. It began that interval three material
  points ahead; during it White's `Qc3-d4` captured Black's queen. Search
  returned at ply 79 with 12 current worlds, but Black was eight material
  points behind and lost at ply 84. Calling this permanent exhaustion would
  misdiagnose a backlog that eventually produced usable states.

These findings justify separating a finished-empty recovery trigger from a
backlog/availability experiment. The small cold-replay development diagnostic
uses only the first finished-empty A and A+B private prefixes, with one
predeclared fresh seed each. It is separate from the strength cohort and does
not change its candidates. Prior checkpoint/DFS failures remain evidence;
direct initial-position replay is an allocation variant of that earlier work.

Evidence: `results/misty-issue-cohort-closed-review-2026-11-11-5.json`.

## Five-game snapshot, November 11 at 11:30 UTC

All five ledger-closed games passed the independent audit, covering 430 decisions
with zero forfeits. A has 1/24 games at 1 point; B and A+B each have 2/24 at 1
point. These are partial results. Neither a candidate nor a feature is selected.
The original screen continues unchanged.

The combined candidate's White win lasted 104 plies and ended 16 material points
ahead. Early queen, knight and rook exchanges looked costly over two plies but
were recaptured over four. Its sustained advantage emerged around promotion at
ply 74 and later captures. Both players used search throughout that win.

The two Black losses have different mechanisms:

- **A+B: exhausted retained support.** By ply 33 the controller had dropped
  1,158,171 pending continuations. It eventually completed the remaining work,
  with 17 current worlds at ply 41 and one at plies 43 and 45. After White's
  `Qd2-e2`, Black reached zero current worlds at ply 47 with no queued work and
  enumeration marked finished. It still had 125.3 seconds on the clock and a
  four-point material lead. The final nine choices were emergency moves; it
  lost after 64 plies, twelve material points behind. This is a contradiction
  of the retained sample, not an unfinished update needing a slightly longer
  slice. The logs do not locate the exact discarded true-history branch.
- **B: hidden mating threat with search functioning.** All 43 decisions used
  search. At ply 83 Black saw White's rook on a8 but not the queen on h8. It
  played `f4-f3`; White's `Qh8-b8` then left every legal Black move fatal in all
  six remaining belief worlds. The final `Kb7-c8` was already a forced loss.
  The queen was on h8 in two of the 32 sampled roots at ply 83, although the full
  actual piece placement was absent. Its final material advantage was five
  points. This motivates examining threat continuations, not claiming that
  belief exhaustion caused this loss or that the final guard missed a safe move.

The belief failure supports a separate follow-up design based on upstream issue
10: cold replay from the initial position with the entire available private
history and a new sampling seed. That differs from continuing an empty queue.
It is not yet registered or implemented, and will not be added to any live arm.
The next diagnostic must include bounded elapsed work, current-endpoint and
private-history validation, no rerolls, and independent depleted histories.
Nonempty reconstructed support would show a recovery mechanism, not a win gain.

Evidence: `results/misty-issue-cohort-closed-review-2026-11-11-4.json` and its
hashed per-game files. The earlier two-game description below is retained.

## Initial two-game snapshot

This is a partial audit of the first two games in the registered 72-game cohort,
not candidate selection or a claim of stronger tournament play. Both are the
white games with seed 82810001. A has 1/24 games complete at 1 point; B has 1/24
at 1 point; A+B has not completed a game at this snapshot. All eligible screens
must finish unchanged.

Both games passed the independent closed-record audit: recorded outcomes,
180+2 clocks, complete telemetry-to-move correspondence, feature configuration,
decision contracts and resource checks. All 176 decisions across both sides
used search, with zero emergency decisions or forfeits. These wins therefore
do not test belief recovery. The frozen parent still had legal, complete,
nonempty beliefs at its final decisions.

- **A, controlled growth:** won after 72 plies, ending 15 material points ahead.
  Two apparent three-point losses by the candidate were followed by larger
  recaptures, illustrating why a single two-ply material window is insufficient
  to call a blunder. At ply 69 the parent's material guard changed `h7h6` to
  `Qb8`, blocking the rook's attack on the king. The candidate's `Rxb8` then
  completed a queen/rook trap. At ply 71 the parent's guard marked every legal
  action fatal in all five remaining worlds; `Kxb8` was not an avoidable last-move
  safety oversight. This describes the realized game, not a causal attribution
  to the expansion change.
- **B, tactical refresh:** won after 104 plies, ending 12 material points ahead.
  It published 49 refreshed policies in 52 decisions. Two incomplete depth-4
  batches were discarded, and one turn had no eligible common leaf actions.
  The parent's loss became materially decisive at plies 75–78: its king guard
  changed the attempted king move to a zero-risk escape, after which White
  captured the rook on g2. Black then played `Qxf4`; White's hidden rook on f1
  recaptured the queen. The true piece placement was present among the 23 searched roots
  at that decision, so this particular queen loss is not explained by missing
  root support. The parent’s final position again had no safe action under any
  of its 32 worlds. More games and matched decision evidence are needed to
  judge the refresh mechanism.

All observations used to describe what each player knew come from that player's
saved view. Full boards are used only afterward for material and root-placement
audits. Piece-placement equality omits castling/en-passant history and is not a
posterior probability. No live candidate was altered from this review.

Evidence: `results/misty-issue-cohort-closed-review-2026-11-11-2.json`.
The pending full-cohort audit additionally checks complete provenance receipts,
balanced pairs and the predeclared selection rule.
# All 38 closed games: guard incidence, November 11, 15:34 UTC

The independent Linux review passed all 38 games and 3,699 decisions, with zero
forfeits, 56 candidate emergency decisions and three parent emergency decisions.
The cohort stopped for host admission before game 39, rather than failing in-game.
Reader: `results/sketch5-misty-issue-cohort-remainder-2026-11-11-v2-preflight/inherited-review.json`.

The passive `results/misty-issue-cohort-guard-incidence-2026-11-11-v1.json` includes
every closed game, both roles and every decision. Among search decisions, an
optional guard failed to finish in 368/549 growth decisions versus 181/569 parent
decisions; for the combined arm this was 376/586 versus 153/591. Tactical refresh
alone was 156/662 versus 145/681. This is consistent with larger search consuming
time that might otherwise complete commit checks. Different trajectories and
positions prevent attributing the score difference to that mechanism alone.

Only six candidate decisions had successive completed guard overrides. Three
preceded a net loss of at least three material points after the opponent reply;
one of those games was still won. Two parent windows also matched that description.
One parent catastrophe guard changed `Re8xa8` to `Kg8-f8`, after which the final
king guard restored `Re8xa8`; `Bg2xa8` followed. That side was already down eleven
material points, so the trace does not establish an otherwise winnable game.
The full records preserve private views and the actual later replies, with no
counterfactual simulation or outcome assigned to an alternate move.

The guard source itself documents that later guards use different thresholds and
may replace earlier choices. This is a design interaction to evaluate explicitly,
not a newly proved correctness error. Retain the previous failed material-veto
studies and do not infer that avoiding all material losses improves king capture.

