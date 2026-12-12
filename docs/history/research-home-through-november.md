# Fog of War chess research

**Active arena v7 and current research incumbent:** [Fogitos Tactical 32](../../dist/fogitos-v7-tactical32.zip). The owner selected this frozen build after it scored 113/200 against submitted v6. The arena confirmed this exact archive is active. [Submission receipt](../../results/arena-fogitos-v7-submission-2026-11-21/release.json) [Selection and verification](../../submission/selected/current.json) · [200-game evidence](../v6-tactical-sampler-32-2026-11-21.md#fresh-200-game-test)

**Submitted Fogitos v5** is [reconstructed Obscuro](../../dist/fogitos-obscuro-overflow.zip), an earlier benchmark. Earlier Misty studies used “frozen v5” as an internal name for arena v4. Their archived results below retain the original labels.

**Arena v6 was [Fogitos Deadline + Reserve RC1](../../dist/fogitos-deadline-reserve-rc1.zip)**, the reliability checkpoint based on submitted v5. The arena activated the tested archive on November 19. [Submission receipt](../../results/arena-fogitos-v6-submission-2026-11-19/release.json) It converted eleven reproduced forfeits into three wins, one draw and seven on-board losses. In 50 fresh games it scored 27 points with zero candidate forfeits. [Evidence and replay examples](../submitted-v5-hard-deadline-reserve.md)

**128-root search experiment.** Fogitos Memory Growth 128 RC4 grows its tree until the turn deadline or a memory safeguard. On the 180+2 clock it scored 12/24 against frozen Fogitos v5. The separate Early Solve variant scored 14.5/24 against v5. Both are available as research opponents. [RC4 Linux archive](../../results/sketch5-fast-material-qualify-2026-11-18-v1/memory/fogitos-memory-growth-128-rc4.zip) · [RC4 games and search measurements](../memory-growth-match-results-2026-11-18.md) · [Early Solve games](../early-solve-128-2026-11-18.md)

**Latest research checkpoint.** Fogitos Threat Reply RC1 searches defensive replies when an opponent can threaten our king. It scored 15.5/24 against frozen v5 and 12.5/24 against its direct parent. Against two historical opponents it scored 22/48 to v5’s 29/48 on matched seeds. Frozen v5 remains our submission choice. [Five-opponent tournament and game analysis](../threat-reply-checkpoint-2026-11-16.md) · [Linux checkpoint](../../dist/fogitos-threat-reply-rc1.zip)

**Parent checkpoint.** [Fogitos Tactical Frontier RC1](../tactical-frontier-checkpoint-2026-11-16.md) is a playable Linux bot that examines replies to promising captures. It scored 17/24 against the deployed release, 9.5/24 against Auxiliary Recovery and 13/24 against Misty Opening. We keep it as a head-to-head opponent. [Download the Linux package](../../dist/fogitos-tactical-frontier-rc1.zip)

Its parent, [Fogitos Live Belief RC1](../visible-defense-and-live-belief-checkpoints-2026-11-16.md), filters impossible observation histories. In its own earlier study it scored 15.5/24 against Auxiliary Recovery, 16/24 against Misty Opening, and 10.5/24 against the deployed release.

**Previous research checkpoint.** [Fogitos Search and Value RC1](../search-and-value-checkpoint-2026-11-16.md) combines the opponent-error model and learned Fog of War evaluator in a playable Linux archive. It scored 11/24 directly against the deployed release. All 176 games passed their operational checks. Frozen v5 remains the submission checkpoint.

**Latest playing checkpoints.** [Native solver speed tests, match scores, and annotated replays](../opponent-slip-search-2026-11-14.md). Compiled Reach RC1 matched the release at fixed work and ran 2.54× faster on the median saved chess tree.

**Earlier self-play experiment.** The student played [256 games against frozen opponents](../on-policy-critic-research-2026-11-14.md). Privileged board information failed to improve return prediction; the release remains the selected checkpoint.

**Prior experiment.** [Training the actor to predict what a move reveals](../private-reveal-fit-2026-11-14.md) finished on four GPUs. Both seeds increased expected late-game king exposure relative to matched controls. The selected submission remains the frozen search checkpoint.

**Private-history policy.** All 512 [teacher games](../private-teacher-data-2026-11-14.md) completed and passed independent replay audit. They yielded 38,146 teaching moves. The [two-seed policy study](../private-teacher-fit-design-2026-11-14.md) closed at 47.6% and 47.1% post-opening top-three agreement, below the 60% requirement for games. The [checkpoint proposal](../private-reveal-learning-2026-11-14.md) tests whether learning what a move uncovers improves those decisions.

**Latest result:** [authentic private rollouts](../streaming-private-rollouts-2026-11-14.md)
completed and independently audited. Retaining histories between turns completed
36/72 queries versus 22/72 when rebuilding, but only 2/24 late-game streams survived;
the diagnostic gate failed. Some nonempty beliefs also missed major hidden pieces.
No playing checkpoint changed. The [actionable research plan](../cross-game-actionable-addendum-2026-11-13.md)
prioritizes a capable private-history base policy with optional bounded search.

**Latest component result:** [private rollout search](../private-rollout-foundation-2026-11-13.md)
passed 24 synthetic exact-reference cases and an independent audit. Each simulated
player sees its own private context; interrupted work resumes. Value RMSE fell
from 0.111 to 0.026 as sampling increased 32 to 512 rounds, with 2.72-second p95 Sketch5 cost.
This qualifies a simulation component, not playing strength. No release change.
The [research plan](../cross-game-actionable-addendum-2026-11-13.md) connects it
to learned private policies, matched continuation values and bounded search updates.

**Latest research result:** [short-context private policies](../short-context-policy-2026-11-13.md): eight GPU fits completed and independently audited. Keeping the last move while removing clock inputs passed noninferiority; the larger attention model predicted expert actions worse and failed admission. No playing bot changed. The [actionable research plan](../cross-game-actionable-addendum-2026-11-13.md) now prioritizes a coherent private-rollout/value interface.

**Latest result:** [exact native history counting](../history-count-development-2026-11-13.md) passed its acceleration gate:2.01×faster,28/120queries complete versus18/120expanded. It still lost to uniform57/120 and completed no late queries, so the inference gate failed. Independent audit passed; no playing checkpoint changed. The [research addendum](../cross-game-actionable-addendum-2026-11-13.md) distinguishes the larger policy/belief/rollout design from narrower sampling experiments.

**Latest component result:** [learned short-window history scoring](../history-surrogate-development-2026-11-13.md) is18–20×faster in the CPU batch check and reduces teacher prediction MSE56–60%, but both models missed the predeclared accuracy gate. No sampler test, games or checkpoint change. Independent closed audit passed; the next design tests richer spatial candidate/context interactions.

**November 13 follow-up:** the [fixed-lag smoothing experiment](../history-bridge-development-2026-11-13.md) passed exact mechanics but failed its development gate: 16/120 complete queries under three seconds versus 60/120 for uniform control. All 120 cases were recovered and independently audited after a reporting-only runner failure, with no reruns. No playing checkpoint changed.


**Later qualification result:** the [frozen version-disjoint test](../history-guidance-qualification-2026-11-13.md) completed 120 queries and failed both roles. Under three seconds no arm reconstructed a ply-48 position; priors completed fewer total queries than uniform. Longer fixed-work runs still exhausted in 30–32 of 40 late cases. Independent audits passed. The earlier development gain remains valid for those cases but does not qualify integration.

**November 13 follow-up:** the [learned history-guidance study](../history-guidance-results-2026-11-13.md) is now implemented and complete. Both frozen model seeds passed the proposal and opponent-prior development gates; the modeled prior reduced hidden-square error by 27–39%. These are consumed development cases, not held-out qualification or playing strength. Independent audits passed; no submission change. Earlier descriptions of an unfinished prototype below are historical.

An Obscuro-inspired Fog of War chess bot, a controlled experiment harness, and a
local replay/experiment viewer for MIT 6.7980. The project asks whether better
belief maintenance, search allocation, or learned policies improve play under
partial observability and a real game clock.

**Current submission checkpoint (November 13):** the evidence-selected package is
[assembled and independently audited](../submission-composition-2026-11-13.md).
It is byte-identical to the existing local v5 / arena v4 release. Fresh tests
scored 14/24 against Resolve, 11/24 against Idle Budget and 11/24 against auxiliary
recovery, with zero forfeits across all 78 games including safety. No matchup
passed the advancement threshold. Use `submission/selected/` for the handoff;
this is a verified checkpoint, not a newly stronger policy or an upload.

**New architecture prototype:** [replay-valid hidden histories](../history-particles-foundation-2026-11-13.md)
now preserve both hypothetical players' private memories and resumable sampling.
All 1,152 published paths passed integrity checks, but uniform proposals completed
only 18 of 36 bounded development queries. This is an interface/cost result, not
a stronger bot; guided proposals and private rollouts remain research work.
The subsequent [cache/lookahead studies](../history-sampling-efficiency-2026-11-13.md)
also failed admission: caching gave 1.58x speedup but five rather than six extra
completed queries; lookahead reduced fixed-work exhaustion from 12 to 6 but
completed fewer queries under the same three-second clock. Both independent
audits passed. Native acceleration is the next proposed component, not a new
playing checkpoint. The [native follow-up](../history-native-results-2026-11-13.md)
now passed: 5.04x speedup with exact semantic parity, 28/36 queries completed
within three seconds versus 10/36 for Python lookahead. All 8,768 published
histories passed independent review. Actual-board coverage stayed 6/36; this is
a faster research backend, not a stronger bot or submission change.

**Latest research:** the [fixed-work data-scale study](../root-data-scale-development-2026-11-13.md)
finished four parallel CPU fits and an independent Linux audit. Broader training
data improved hidden-square prediction by 7.16%/5.60%, but the required cohort
gate failed because one model regressed on whole-placement probability. No model
was integrated. The [cross-game research report](../imperfect-information-research-2026-11-13.md)
compares major imperfect-information approaches and proposes compatible history
sampling followed by learned private-information rollouts. The sampling
prototype is implemented; the learned policy/rollout system remains a design,
not a stronger submission.

**Latest model result:** the [fixed training-budget study](../optimization-budget-development-results-2026-11-13.md)
completed on four Sketch5 GPUs with clean independent audits. Training for24
instead of8epochs improved hidden-board log loss by10.26%/11.14%. One seed passed
all development checks, but the other still worsened hidden-square Brier versus
its equally trained raw control. The required two-seed gate failed; no model is
selected or integrated. The [earlier spatial-attention study](../spatial-belief-development-results-2026-11-13.md)
also remains closed/failed. All checkpoints and negative results are preserved.
The subsequent [two-order decoder study](../ordered-belief-development-results-2026-11-13.md)
also completed with clean independent audits but failed its two-seed gate.
Hidden-square Brier improved 2.55% and 0.38% versus Forward; the second seed
worsened occupied-square predictions. No model was selected or integrated.

**New diagnostic:** [scoring the release's existing roots](../root-likelihood-diagnostic-2026-11-13.md)
with four fixed completed models improved hidden-piece probability error by
3.3–4.3% over uniform weights across 72 archived games. Independent arithmetic
review passed. No search or moves changed, no model was selected and earlier
generation gates remain failed. This motivates fresh root-weighting qualification;
it is not a strength result. The subsequent [fresh qualification](../root-weighting-results-2026-11-13.md)
completed 72 unchanged-release games and both-model scoring with clean audits,
but failed its fixed gate. Hidden-square error improved 2.43%/1.86%; the second
model's paired interval includes zero. Both improved occupied-square estimates
but worsened empty-square error, especially when the true placement was absent.
Neither is integrated. The exact supervisor is closed; no new playing job is
registered. See the report for the next bounded design question.

**Latest completed research:** the [streaming recovery confirmation](../recovery-confirmation-results-2026-11-13.md)
finished **48.5/100** against the frozen submission checkpoint (38W/21D/41L),
zero forfeits and a clean independent audit. Its paired 95% interval is39–57.5%,
so confirmation failed despite the earlier15.5/24screen. Recovery restored
search on31turns, but37of41losses had no emergency fallback. Preserve it as a
research checkpoint; no package/default/upload change or automatic replication.

**Earlier model result:** the [joint hidden-board prediction study](../joint-belief-learning-2026-11-13.md)
passed integrity checks but failed its improvement gate: two seeds reduced
held-out log loss by 1.62%/1.86%, below the required 5%. One also worsened sampled
occupied-square probabilities. No model was promoted or added to the playing bot.

**New mechanism finding (November 13):** about 76% of experimental neural proposals
violate piece inventories implied by private captures. An independent audit agreed
on all 32,768 draws; all actual positions passed. See the
[inventory report](../joint-belief-inventory-findings-2026-11-13.md). Next is
constrained generation; this sampler is not in the playing bot.
The [constrained decoder](../inventory-decoder-results-2026-11-13.md) now fills
every test batch with valid inventories at43–44ms local CPU p95, but worsens
piece-location scores with the old weights. The subsequent V2 data collector
stopped on a metadata timeout before downloading a replay; its partial cache is
preserved. The separately qualified V3 collector completed 3,614 replays under
`data/public-top20-2026-11-13-v3` (1,412 downloaded, 2,202 reused), selecting only
games where both teams are in the frozen top20 snapshot. The new learning
pipeline passed engineering checks on existing training fixtures. Collection
and fresh-family audits are now complete, and the registered
[inventory-conditioned study](../inventory-conditioned-learning-results-2026-11-13.md)
completed all four matched fits and six evaluations with clean independent audits.
Both seeds failed: log-loss gains were 4.28% and 3.94%, below the 5% gate, and
piece-location Brier scores remained worse than the raw-decoder controls. Valid
inventories and fast inference did not establish sufficient predictive quality.
All 8,104 fetched artifacts are preserved; no model enters the submission.

**Earlier architecture track (November 12): continual imperfect-information search.**
The user requested a fundamental architecture change. The new
[continual-search track](../continual-search-architecture-2026-11-11.md) retains
search structure and the previous strategy across decisions, with fresh regrets
for a changed subgame. Its native prototype passed eight private-transition
checks on Sketch5, retaining expanded analysis in seven. A grouped resolver
also passed exact toy-game and saved-tree arithmetic checks. Explicit search-game
entries and informed new roots are qualified. The first continual controller
passed four short on-policy episodes (36 legal, within-budget decisions),
retaining expanded analysis on five decisions. The subsequent Resolve/Maxmargin controller passed 576 exact update checks and
48 private gameplay decisions, reusing expanded search on ten. The native boundary calculation then matched 31 paired reference checks and was
97.54× faster for that phase. Its overall gate failed on a reference policy
deadline, and two startups exceeded 13 seconds. Native private conditioning subsequently passed 37 exact transition checks and
41 legal, within-budget decisions, with about 82× phase speedup. Total transfer
stayed below 0.10s in those episodes. The complete fresh full-game screen scored
**13.5/24 against matched cold search** (one numerical crash included), and
**5.5/24 against frozen Fogitos v5** (zero forfeits). Neither comparison advances.
The new startup admission completed all 104 initializations without a failure.
These results supersede the encouraging earlier partial screen; retained search
has not established a strength gain. A subsequent
[decision-directed world-discovery diagnostic](../decision-directed-discovery-findings-2026-11-12.md)
adds missing counterexample worlds to an already analyzed tree and solves again.
It improved two immediate-danger decisions in eight historical contexts relative
to equal-size random additions, but a third represented threat remained selected.
A subsequent normal-turn qualification passed all 16 decisions, including six
augmentations, with no emergency moves or evaluator restarts. The first full-game
[discovery screen](../discovery-fullgame-results-2026-11-12.md) completed all
eight safety and 48 strength games. It scored **10.5/24 against random additions
and 10.5/24 against frozen v5**, with zero forfeits and clean independent audits.
Neither advances. One of 1,784 screen decisions exhausted belief; the weak score
was mostly a search/decision-quality problem. A
[sampled regret solver](../sampled-solver-foundation-results-2026-11-12.md) passed
arithmetic and finite-game convergence checks, but root-only sampling was31%
slower at matched node work and failed its efficiency gate. It is not integrated
into a playing bot. The follow-up
[external-sampling solver](../external-sampling-results-2026-11-12.md) also
passed correctness checks but failed its equal-time gate: 36% lower equilibrium
error at equal node work, yet 42% higher error at equal time because of its
implementation cost. The subsequent
[native comparison](../native-sampling-results-2026-11-12.md) also passed
correctness but failed its usefulness gate: sampled equilibrium error was 2.83
times dense at equal time. Both chose the same top move in all 32 comparisons.
Sampling is deferred. The first
[private-history continuation pilot](../continuation-value-results-2026-11-12.md)
completed32paired continuations on25Sketch5 lanes with a clean independent audit.
Twelve of16parent-action branches varied outcomes across their two seeds. This
qualifies the data pipeline, not a learned evaluator or stronger bot. The subsequent [grouped history-value diagnostic](../history-value-results-2026-11-12.md)
trained six fixed models on 43 historical families. Both memory-model seeds
failed to beat calibrated search scores; their fast inference does not justify
integration. The private-belief corpus subsequently stopped at335completed
games because five logging operations exceeded its50ms allowance. All played
games passed rules, private-input and clock audits, with zero forfeits. The
engineering study remains failed. The subsequent144held-out games finished
without forfeits, but one actor lost its60record buffer during shutdown, so
model fitting remains unadmitted. A [parent-owned recorder](../belief-value-ipc-qualification-2026-11-12-v1.md)
passed forced-shutdown contracts, eight Linux fixed-work comparisons and24short
games with a clean independent audit. The separately registered
[fresh 144-game collection](../belief-value-holdout-protocol-2026-11-12-v2.md)
completed with a clean independent audit: 8,194 private decisions and zero
forfeits. The [model comparison](../belief-value-model-results-2026-11-12.md)
completed eight fits on two Sketch5 GPUs with a clean independent audit. Both
joint-belief models failed prediction: Brier errors 0.159/0.153 versus
0.110/0.110 for calibrated search/private scalars, despite passing CPU latency.
All 479 sealed games and grouped splits are preserved. No model enters a bot.
The next direction is private action proposals learned from stronger public
players. The [public export foundation](../public-policy-foundation-results-2026-11-12.md)
passed: 44,756 top-five teacher decisions, private legal sets matching all
186,596 source decisions, and fixed 228/50/54 training/validation/test groups.
The [six-model comparison](../public-policy-model-results-2026-11-12.md) then
reduced held-out action log loss by about17% versus a learned linear baseline,
but failed its60% top-three coverage gate (about51% overall/45% after opening).
CPU latency passed at about1ms per query. A separately registered
[full-support exploration role](../public-prior-foundation-results-2026-11-12.md)
then passed native/default-off checks and8fresh private histories. It changed
analysis but selected the same final moves as uniform exploration in all8.
The [on-policy comparison](../public-prior-games-results-2026-11-12.md)
completed both screens:11.5/24againstUniform and13.5/24againstfrozenv5, with zero
forfeits and clean independent audits. Neither advances. Gameplay analysis
identified an inherited material-prune bug that can override search with certain
sampled king loss. Its [isolated correction](../guard-monotonic-results-2026-11-12.md)
passed223private contexts, correcting all36adverse component redirects. After a preserved preflight failure on optional-guard completion, a fresh
qualification separated fixed-work raw parity from timed cancellation. All8safety
games passed; the [completed frozen-v5 screen](../guard-monotonic-games-results-2026-11-12.md)
scored **12.5/24** (11W/3D/10L), with zero forfeits and a clean independent audit.
It did not advance. Only3/1,112candidate decisions had empty belief; most losses
involved earlier material deterioration and search/decision-quality problems.
A subsequent [eight-position response audit](../readout-response-results-2026-11-12.md)
passed exact observer parity and independent current-value checks. Computing an
opponent best response inside the same sampled trees changed the uniform best
move in0/8cases; no playing improvement is established. The next proposed question
is action ranking in paired private continuations beyond the existing tree.
The [paired action-ranking study](../paired-action-continuations-results-2026-11-12.md)
completed all 240 continuations across 15 positions and eight families, with a
clean independent audit and no forfeits. Historical scores agreed in six cases,
reversed in five and tied in four; aggregate evidence is inconclusive. The actual
policy already avoided the clearest score-table trap, and six branches began
with empty cold-reconstructed belief. State-consistent training targets need
further design; no learned model or stronger bot follows from this diagnostic.
The [private-checkpoint foundation](../private-checkpoint-results-2026-11-12.md)
then passed six exact policy-parity cases and29,778 interrupted-belief updates.
It preserves retained worlds and unfinished enumeration without cold replay;
the full262,144-world export/restore took0.195s. This is belief-only transport
and actual-policy recording, not a whole-controller clone or a strength result.
The [controller checkpoint qualification](../controller-checkpoint-results-2026-11-12.md)
then preserved all nine usable follow-up decisions across six fresh contexts by
restoring private state and replaying completed Stockfish queries. Cold evaluator
controls changed values in all five usable contexts and a move in one. This
qualifies a restricted fixed-work continuation pipeline, not stronger play.
The [stateful action comparison](../stateful-action-continuations-results-2026-11-12.md)
then completed 128 paired continuations from eight fresh private checkpoints,
with a clean audit and no failures or censoring. It found concrete missed
multi-move opportunities, but no clear aggregate advantage for either action
rule. These are development targets, not a trained model or strength gain.
A larger [action-value corpus](../action-value-corpus-2026-11-12.md) stopped after
561 clean source workers and one collector failure. Exact replay proved that
the collector rejected a valid retained policy at the existing tree-size limit;
the bot had neither timed out nor exhausted its belief. An isolated
[collector qualification](../action-value-capacity-findings-2026-11-12.md)
passed all17workers and an independent audit, matching390ordinary decisions and
restoring both follow-ups after the capacity stop. The separately registered
[fresh corpus V2](../action-value-corpus-v2-2026-11-12.md) completed 768 source
episodes and 5,352 continuations with zero failures. The subsequent
[four-model fit](../action-value-learning-results-2026-11-12.md) passed every
independent audit but failed the offline improvement gate: learned choices
scored 48.71%/49.30% continuation points versus 50.47% retaining the original
move. No model enters a playing bot. The failed corpus V1 remains excluded from
fitting. A [paired-advantage objective](../paired-advantage-design-2026-11-12.md)
is now collecting fresh evaluation data with 16 paired repeats per action on
64 Sketch5 CPU lanes. All 256 source episodes finished without worker failures;
continuations are in progress. The separate fitting workflow passed synthetic
checks but awaits the completed, independently audited corpus. No new model
or playing improvement is established.
Separately, [1,910public games](../arena-learning-corpus-2026-11-12.md) with
both teams in the saved top20snapshot are downloaded and fully audited.
They are not included in this private-model experiment.
No useful new evaluator or playing-strength gain is established yet.
No playing integration follows these diagnostic results.
No top-five result or default change is claimed.
Other small guards remain deferred; this correction addresses a reproduced safety invariant.

Historical search bots are frozen evaluation opponents. The first neural pilot
demonstrated learning, and a completed continuation scored 87/128 against its
warm start in fresh unclocked games. CPU protocol qualification passed; a
Linux historical-bot screen remains undispatched after prior host-admission
failures. A separate [Mac historical-Misty screen](../selfplay-historical-screen-2026-11-11.md)
completed at **0/24**, with zero forfeits and a passed independent audit. Earlier
neural/rules-opponent gains did not transfer to that frozen search checkpoint.
The [72-game Misty comparison](../misty-issue-parallel-results-2026-11-11.md)
is now complete: controlled growth 9/24, tactical leaf refresh 10/24, and their
combination 10/24. None advances. The user authorized parallel Sketch5 execution;
the last 34 games finished in 10 minutes 21 seconds with 30 simultaneous lanes.
The first 38 serial games remain separately identified. There were no forfeits,
but five games failed incomplete king-guard audits; all outcomes are retained.
Parallel games and broad available CPU/GPU use are now the standing policy,
with source ownership, resource accounting and frozen checkpoints preserved.
The independent [threat-stratified root sampler](../misty-threat-strata-2026-11-11.md)
finished its Mac screen at **8.5/24** with zero forfeits and did not advance.
A narrower [learned private move prior](../private-move-prior-2026-11-11.md)
passed independently audited held-out prediction checks with about 15% lower
log loss than the fixed heuristic in both training seeds. The Linux CPU latency
gate subsequently failed (140–164 ms p95 for 256 views, versus 50 ms required).
A separate persistent-history likelihood diagnostic also failed availability and
efficacy. Neither has been integrated into a playing bot.
See the [new architecture](../fogitos-new-architecture-2026-11-10.md)
and [latest neural evidence](../selfplay-memory-and-continuation-2026-11-11.md).
A [CPU feasibility probe](../selfplay-cpu-training-2026-11-11.md) also passed,
and the larger CPU opponent-pool study completed all four training arms and
1,024 evaluation games. Its [generalization gate failed](../selfplay-cpu-league-result-2026-11-11.md):
one league model improved against its control but regressed against capture-greedy play.
These results do not establish arena or top-five strength.
A separate [exact private tactical filter](../selfplay-certified-policy-2026-11-11.md)
scored 143/256 against the same frozen neural model without it. Its exploratory
gate and independent audit passed, but its interval includes 50%; historical-bot
strength remains unestablished. These earlier Misty and neural checkpoints remain
comparators for the new architecture, with compute dispatched under the registered
ownership controls.

For a consolidated account of completed experiments and the new v2 release candidate,
see the [November 4 overview](../experiment-overview-2026-11-04.md).

**The benchmark remains the frozen native Adaptive bot.** New features are
isolated, opt-in experiments; none of the recent Linux candidates has earned a
default promotion. This is a research implementation, not the authors' official
Obscuro code or a claim of full paper reproduction.

Latest local work: [early risk scanning plus larger search](../capacity-early-safety-2026-11-04.md)
passed its mechanism/safety checks but finished **14.5/24** in its Mac screen,
below advancement. The independent completion audit passed with zero failures.
A subsequent [native solver diagnostic](../misty-counterfactual-reach-results-2026-11-04.md)
confirmed missing opponent path weighting in full-width regret updates. The
isolated correction passed analytic, parity and Kuhn tests, but its first
standard-clock safety game forfeited after detecting inconsistent information-set
actions. [Private-history inspection](../misty-infoset-castling-2026-11-04.md)
identified omitted acting-player castling rights. The [private-history refinement](../misty-private-castling-results-2026-11-04.md)
passed its 29-process preflight and [eight independently audited safety games](../misty-private-castling-safety-2026-11-04.md).
Its separate [24-game Mac strength screen](../misty-private-castling-screen-results-2026-11-04.md)
finished at **11.5/24**, below advancement, with a clean independent audit.
Prepared Linux larger-search work is not selected by the failed
local screen. The timing cohort has also finished without selecting a candidate.
The preceding [larger-tree safety failure](../tree-capacity-2026-11-04.md)
remains preserved; no playing-strength improvement is established by these checks.
Earlier [deeper search plus refinement](../deep-refinement-2026-11-04.md)
reached deeper nodes and used otherwise unused solve time, but its composition
gate failed and no games launched. Separate deadline checks passed while
revealing incomplete late tactical checks. No strength improvement is claimed.
A [fresh likelihood advisory](../likelihood-shadow-2026-11-04.md)
passed availability and integrity checks on two capped diagnostic games, but
has not shown stronger play. Eight of 28 sampled forecasts omitted the actual
board; weighting cannot recover missing support.
Previously, a [fixed opponent prior](../observation-prior-2026-11-03.md)
improved observation prediction by about 16%, but failed its coverage gate on one
empty-belief query. No bot integration or games followed.
The earlier [continuation evidence](../continuation-evidence-2026-11-03.md)
exposed a synthetic belief-filtering gap but removed no boards in 48 historical
queries; its activation gate failed and no integration followed.
The corrected [balanced search-root sampler](../balanced-root-sampling-2026-11-03.md)
passed correctness but failed its fresh usefulness gate: three of eight positions
improved, below the required five. No sampler wire or strength games followed.
The earlier V1 Linux preflight remains withdrawn after a timeout-bias finding.
The frozen early-guard/shield/captor cohort finished its 72 strength games at
13.5/24, 10.5/24 and 10.5/24 respectively; no candidate advanced.
See [research status](../research-status.md) for dated scores and evidence;
partial results do not promote a default.

The completed user-requested comparison isolates [dynamic time allocation on frozen
Misty Idle Budget](../misty-time-allocation-2026-11-04.md): 2/4/6-second ceilings
with the same clock-dependent scaling, against the current five-second policy.
Local and Linux mechanism checks and all 24 safety games passed. The three
24-game strength comparisons scored **9.5, 13.5 and 13 points**, all below
advancement; the [independent terminal audit passed](../misty-timing-results-2026-11-04.md). A separate, default-off
[material guard optimization](../misty-material-guard-scheduling-2026-11-04.md)
passed local fixed-input, full-turn and eight capped wire safety games. It
finished its separate Mac screen at 11.5/24 and did not advance. It is
not part of the timing cohort and has no Linux strength result;
retained-belief exhaustion remains a documented weakness.
A separate 24-game local screen of the safety-tested larger/deeper-search
composition finished at 14.5/24 against its early-scan-only control. The intervening
[cancellation diagnostic](../misty-search-stop-2026-11-04.md) reproduced
tree-capacity and time-deadline stops in different private-root contexts.
Neither diagnostic results nor partial Mac scores establish Linux strength.
A separate [larger-belief diagnostic](../misty-belief-capacity-2026-11-04.md)
failed its usefulness gate: more retained work did not yield fewer empty turns.
No games followed that result.

## Start here

| What you want | Read |
| --- | --- |
| Understand the bot, beliefs, search, and fallbacks | [Architecture](../architecture.md) |
| See what worked, failed, or is still running | [Research status](../research-status.md) |
| Set up, inspect jobs, or contribute code | [Development guide](../development.md) |
| Restore historical sources, replays, and results | [Evidence and artifacts](../artifacts.md) |
| Find detailed reports and papers | [Documentation index](../README.md) |
| Understand benchmark gates and experiment layout | [Benchmark guide](../../benchmarks/README.md) |

## Browse the experiments locally

From the repository root, using standard-library Python 3.10 or newer:

```sh
# A fresh clone has a compressed evidence archive instead of a populated results/.
python3 scripts/research_archive.py restore
python3 scripts/visualize.py
```

Open [the experiment log](http://127.0.0.1:7980/experiments) or
[the replay viewer](http://127.0.0.1:7980/). The viewer supports full-board and
player-private perspectives, stepping through moves, clocks, and bot telemetry.
The [live runs dashboard](http://127.0.0.1:7980/live) refreshes opening-study scores
and recent Sketch5 job states every 30 seconds while open. Run `make viewer`
to start it. With the shared Sketch5 session closed it shows timestamped cached
results. The replay room and experiment log read local files.

Existing workspace with newer results: do **not** restore over them. The restore
command refuses conflicting files; use a separate checkout or `--destination`.
See [artifact instructions](../artifacts.md).

To check the November 23 v7 matches against live Sketch5 results, run
`python3 scripts/check_v7_runs.py` from the repository root with the shared SSH
session open. It prints the queue, completed games, points, forfeits and scores on
openings that have finished in both colors. Use `--cached` for the last local results.

## The implementations

| Entry point | Purpose |
| --- | --- |
| `run.sh` → `agent/` | Early Python heuristic bot and packaging smoke tests |
| `run_reference.sh` → native `--mode reference` | Paper-oriented search reconstruction |
| `run_research.sh` → native `--mode research` | Adaptive controller with clock guards and fallback policy |
| `reference/`, `research/` | Python reference implementations, native bindings, and research policies |
| `benchmarks/<idea>/` | Isolated patches, probes, audits, and tests for experimental candidates |

The working `native/` tree contains later opt-in experiments. For an **exact
benchmark comparison**, use the frozen source/runtime identifiers in the protocol,
not whichever binary happens to be built from HEAD. Linux incumbent sources are
archived at `results/sketch5-2026-10-25/incumbent`; the original Mac reference is
`results/arena-openings-v1`. Their scores and binary hashes are kept separate.

## Run locally or on Sketch5

**Local execution is supported and is Make's default.** On macOS or Linux, install
Python 3.10+ for tooling, `uv`, Make and a C++17 compiler (Xcode command-line tools
on macOS; GCC on Linux). The setup target creates a Python 3.14 environment.

```sh
make setup
make test                     # Python/referee checks; native tests may skip until built
make reference-setup          # Pinned Stockfish + C++ bot; initial build downloads sources/NNUE
make test                     # Includes available native integration tests
make research-match           # Current Adaptive vs capture baseline, one color-balanced pair
make viewer
```

For a short local smoke game, not a strength evaluation:

```sh
make research-match SECONDS=0.1 WORLDS=32 MAX_PLIES=40 BASE_TIME=15 INCREMENT=0.1
```

**Sketch5 is our shared compute backend**, not a dependency for local use. Add
`COMPUTE=sketch5 JOB_ID=your-unique-id` to dispatch a build/test/match there:

```sh
make test COMPUTE=sketch5 JOB_ID=collaborator-check-01
make remote-status
make remote-fetch
```

Both paths serialize compute through the repository lock. Do not use `make -j`
for timed work or run builds beside a match. Close a local casual-play server if
it owns the slot before starting another local job. Remote sources remain locked
while a job runs; local edits do not affect that deployed job until uploaded.

Our registered research cohorts continue on Sketch5, with Linux results kept
separate from local/Mac runs. The [development guide](../development.md) covers
configuration, custom runs and prerequisites. Never rerun historical runners just
to explore the repo: many allocate fixed seeds and advance through gated stages.

A fresh clone contains source, protocols, tests, viewer assets, and a sharded,
compressed evidence archive. Executables, virtual environments, credentials,
large belief dumps, and trained binary weights are excluded. Rebuilding creates a
new runtime and requires new provenance for comparisons. [Artifact details](../artifacts.md).

## Repository map

- `native/`: C++ rules, belief enumeration, evaluator bridge, search, and controller.
- `agent/`, `reference/`, `research/`: Python bots, bindings, and learning code.
- `benchmarks/`: experiments, locked protocols, audits, and compact evidence.
- `scripts/`: setup, remote worker/client, packaging, archive tools, and local servers.
- `tests/`: Python regression checks; native tests also live beside their C++ code.
- `viewer/`: replay, experiment dashboard, and casual-play interfaces.
- `docs/`: architecture, current status, methods, and dated research reports.
- `vendor/mit-starter/`: unchanged course referee and starter assets.
- `results/`, `reference/assets/`, `.build/`, `dist/`: generated, ignored work products.

## Attribution and research honesty

Based on [Obscuro](https://arxiv.org/abs/2506.01242), with a pinned Stockfish 14
engine and the course referee. See [reproduction limits](../obscuro-fidelity.md),
[upstream provenance](../provenance.md), and [AI assistance log](../../AI_USAGE.md).
Starter assets retain their supplied licenses; this repository does not assert a
new blanket license. Keep course/private artifacts private unless redistribution
has been explicitly authorized.

## November 13 — submission assembly requested

The user redirected work to a submission checkpoint. The strongest supported
combined policy remains the frozen local Fogitos v5 archive, deployed as arena
v4; later experimental additions have not established a stronger replacement.
The exact checkpoint is packaged at `dist/fogitos-selected-2026-11-13.zip`.
Fresh validation completed:14/24vsResolve,11/24vsIdle Budget,11/24vsauxiliary,
plus six safety games; zero forfeits and independent replay/provenance audit
passed. None reached15points, so no new stronger-policy/default/upload claim.
The same ZIP is already active as arena v4. Read
[the composition and result ledger](../submission-composition-2026-11-13.md).
The public-data collector's metadata timeout and zero replay downloads remain
preserved; model work is deferred and no experiment is running. See coordinator
`submissionComposition20261113`.
