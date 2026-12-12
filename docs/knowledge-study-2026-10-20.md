# Opponent beliefs, threat retention, and short continuations

This study implements and tests the three hypotheses from the previous
[belief-sampling study](belief-sampling-study-2026-10-20.md). The incumbent is
our native C++ Adaptive at commit `7c79a6d`, an independent reconstruction and
extension rather than the Obscuro authors' executable.

**Decision: retain the original C++ Adaptive as the default.** None of these
changes established a playing-strength improvement. Opponent-action prediction
improved on new games, but the model did not win more in screening. Ungated
continuations failed to confirm their promising screen and lost badly in the
longer-budget check. The targeted risk-gated revision also lost its primary
validation. Every feature remains opt-in.

The completed study contains **128 official-referee games**, **32 matched-history
retention reconstructions**, and **four additional loss-position reconstructions**.
Neither side forfeited in any game. There were 123 king-exposure endings and
five repetition draws. Reconstruction runs and individual moves are not extra
independent match trials.

## Concrete changes

### Opponent-aware beliefs

`--opponent-model` maintains an independent, weighted particle filter alongside
the main feasible-state enumerator. It branches hypothetical opponent moves
using a softmax policy over captures, development, and visible threats. The
policy scores only that hypothetical opponent's observation and legal actions;
it never chooses based on hidden pieces. Twenty percent uniform action mass
keeps every legal move possible. Systematic resampling bounds the filter at
256 particles, with multiplicity retained as probability mass.

New search roots use a 50/50 mixture of this posterior and broad feasible-state
coverage. Duplicate samples are aggregated and their multiplicities enter the
fresh-root prior. Existing carried-tree reach/gift calculations remain intact.
If the main tracker depletes while the independent filter still has compatible
states, those states restore the main tracker. Conversely, a depleted model
can restart from the main tracker's current support. Both operations use only
the player's private history. A separate `--model-uniform` control replaces the
opponent policy with uniform legal actions while preserving the second tracker,
root mixture, and recovery mechanism.

This is an approximate belief model with a hand-designed opponent policy. It
is neither a calibrated posterior for the actual opponent nor a new equilibrium
guarantee. The per-turn model update budget is 35 ms, inside the game clock.
Final source review also added deadline checks inside the modeled sampler's
uniform rejection loop. This protects sparse eligible-root cases. The model
matches use the frozen first version; the second snapshot includes this
hardening, which is inactive in its continuation-only comparisons.

### Threat-based retention

`--threat-retention` partitions a uniform candidate reservoir by the attack mask
around our king, rather than by the enemy king's location. It reserves one
state for each represented threat profile when possible, then spends remaining
slots on ordinary coverage. The reservoir has up to `max(16384, 4*retained)`
states, bounded by the current support. Coverage is guaranteed only for profiles
seen in that reservoir and when the retention budget permits. The 80 ms
computation ceiling also obeys the turn deadline; failure falls back to uniform
retention. Retained states remain an unweighted support approximation.

### Observation-consistent continuations

`--continuations` evaluates up to four search candidates on 16 sampled feasible
boards. For each candidate it simulates three visible-information opponent
policies, then groups possible successor boards by our intervening observation
history. It chooses one common response within each group. Consequently it
cannot select different responses to indistinguishable hidden boards.

For each candidate, the minimum expected value over the three complete
continuation policies is blended equally with the search value. A challenger
must improve the blended score by more than 0.03 to replace the original action.
Continuation leaves use the native king-exposure, fifty-move, and no-action
checks, plus a bounded material heuristic for nonterminal positions. These
short rollouts do not reconstruct earlier threefold-repetition history. The
entire audit is limited to 80 ms and the
remaining turn budget. An interrupted audit leaves the move unchanged.

This is a small, explicit three-ply heuristic. It is not a reproduction of the
multi-valued-state algorithm, a learned value network, or a safe-solving theorem.
The original search blueprint remains available for reuse, while the recorded
private history and reported move policy reflect the executed action.

### Targeted revision: check risk before overriding search

During the first confirmation batch, seed 22001 Black exposed a specific
failure: `f7e6` moved the pawn shielding the king on h7 from a hidden rook on a7.
The original search move, `Kh7-g7`, would survive on that same board. This is
development evidence for a revision, not a test result for that revision.

`--continuation-risk-cap 0` retains the continuation evaluation but checks its
proposed override on up to 4,096 feasible states. It rejects the proposal if its
estimated immediate king-exposure fraction exceeds the original search move's
fraction. When the pool has at most 4,096 states the check is exhaustive over
that pool; larger pools use a fresh uniform sample. A separate RNG keeps this
audit from consuming the continuation sampler's random stream. Deadline
exhaustion preserves the original action. The existing 80 ms continuation
ceiling covers both steps.

This protects a measured property of the current feasible-state approximation;
it cannot guarantee safety on an omitted true board or identify a correct
posterior. The tolerance is fixed at zero before new validation. The revision
receives 24 fresh primary games, eight games against the ungated variant, four
short-clock games, and four games at the one-second search budget. All are
retained. No further parameter search is part of this study.

## Design and checks

All normal games use the official subprocess referee, 180+2 clocks, a
0.15-second search-loop ceiling, a 256-root target, a one-million-state cap,
4,096 retained states, and checkpoint recovery disabled. Construction, model
updates, and continuations count against the same game clock. The actual root
count can exceed its target through tree reuse. These are local Mac games,
not the arena's CPU/memory sandbox.

The four screening configurations each play seeds 21001–21004 in both colors.
Variant order is shuffled within each seed. Both sides use the same frozen
executable; only candidate flags differ. Compilation and offline reconstruction
finish before matches begin. The pre-recorded selection rule chooses the highest
screening score above 50%, breaking ties by fallback count and then decision
time. The uniform-model ablation is eligible. The selected configuration must
then play all 16 fresh paired seeds 22001–22016, independent of interim results.
Screening alone cannot justify promotion.

All strength claims concern this single incumbent opponent. Color pairs share
a seed and are resampled together for bootstrap intervals. The short clock
and one-second-budget runs are separate configurations, not extra trials for
the primary confirmation. The games use time-bounded search, so scheduling and
hardware can change trajectories even with the same seed. The exact parity
checks instead use serial fixed-work replay. There is no arena Elo estimate,
cross-opponent tournament, or claim about the authors' original bot here.

Native checks cover indistinguishable-observation policy invariance, the gap
between a common response and an illegal full-information response, rare-threat
retention, weighted sampling, model update phases, deadline invalidation, and
restoration from compatible model states. The 62 existing official/project
tests pass with these checks included. Eight recorded fixed-work search
decisions match the frozen incumbent exactly when experimental flags are off.

## Mechanism diagnostics

On 1,140 incumbent actions from 24 prior screening games, the visible-only
policy achieved mean negative log likelihood **2.9852**, versus **3.3502** for
uniform legal-action predictions: a **10.9% reduction**. Mean multiclass Brier
score was **0.9012 versus 0.9597**, also lower. These are recorded-game diagnostic
predictions, not proof that the resulting posterior or playing policy is better.
No parameters were fitted on these actions.

The same fixed predictor also scored **1,543 new incumbent moves** from the
32-game confirmation. Mean log loss was **3.0046 versus 3.3572** for uniform
predictions, a **10.5% reduction**; Brier score was **0.9119 versus 0.9599**.
Thus the predictive effect persisted on new trajectories, while the playing
strength claim still failed its separate test. Moves within a game are
dependent; these averages are diagnostic metrics, not independent trial counts.

The retention audit replays eight prior baseline histories with two resampling
seeds per method. Uniform and threat retention each complete all 16
reconstructions and contain the true board on **1,272 of 1,280 observations**.
Both lose it at least once in six reconstructions. This audit shows no true-state
coverage improvement. Referee truth is used only offline, after inference.

## Research connections

Obscuro identifies opponent-model-based state sampling as future work. Our
weighted filter and broad-coverage mixture instantiate a bounded version of
that hypothesis, with an ablation separating policy weighting from a redundant
tracker. [Zhang & Sandholm](https://arxiv.org/html/2506.01242v2#S5)

Depth-limited imperfect-information solving motivates evaluating different
continuation strategies instead of assigning each state one unconditional
value. Our prototype also enforces a common response across indistinguishable
observations, but uses a short heuristic rollout rather than that paper's full
algorithm. [Brown, Sandholm & Amos](https://arxiv.org/html/1805.08195)

Penumbra uses particle beliefs and representations of information states in
Reconnaissance Blind Chess. It motivates keeping inference and information
constraints explicit; its sensing rules and mechanisms differ from these MIT
FoW experiments. [Clark](https://arxiv.org/abs/2110.01810)

## Match results and artifacts

The completed interleaved screen has eight games per configuration:

| Candidate / unchanged incumbent | Wins | Draws | Losses | Fallback decisions |
|---|---:|---:|---:|---:|
| Weighted opponent model | 3 | 0 | 5 | 18 |
| Uniform-action tracker control | 4 | 0 | 4 | 0 |
| Threat retention | 3 | 0 | 5 | 57 |
| Short continuations | 5 | 3 | 0 | 0 |

No configuration forfeited. Both independent-tracker versions restarted their
model 14 times; neither restored a depleted main tracker in this normal-clock
screen. Thus the recovery branch is not an explanation for their scores.
Threat retention executed 13 reductions with no retention-audit deadline aborts.
Continuation evaluation completed on all 360 candidate decisions and changed
104 moves, with no audit aborts. These are interventions that actually executed,
but the small screening scores alone cannot establish their causal effects.

An offline audit of the 104 continuation overrides found one immediate loss
avoided and none introduced. In seed **21002, White, ply 107**, the original
search selected `Ke2-d1`, which would expose the king to the hidden queen on h1.
The continuation chose `Qa8-c8` instead. The game ultimately drew by repetition.
This is a concrete correction on the actual pre-move board; it does not explain
the other game outcomes or estimate the full counterfactual trajectories.

The selected continuation configuration finished its unchanged 32-game
confirmation at **17 wins, zero draws, and 15 losses: 53.1% score**. The paired
bootstrap 95% interval is **37.5–68.8%**. This does not establish an improvement
over the incumbent. The screen's 81.25% score did not persist on fresh seeds.
There were no forfeits, 33 fallback decisions, and 516 overrides among 1,509
completed continuation audits. No audit hit its deadline. Mean total decision
time was 0.316 seconds, including belief work and search construction as well
as the 0.15-second search loop; the slowest decision was 2.634 seconds.

At the native default one-second search-loop ceiling, unchanged continuations
finished **1 win, 1 draw, and 6 losses: 18.75% score** over eight games. This
small separate-budget check gives no support for using the heuristic when the
incumbent has longer to search. It must not be pooled with the faster-budget
confirmation as though they were one configuration.

Every screening configuration receives four games at 2+0.05 clocks against the
incumbent. These completed at 3–1 for the weighted model, 4–0 for its uniform
control, 2–2 for threat retention, and 3–1 for continuations, with no forfeits on
either side. Four games cannot establish strength; this is principally a clock
compatibility check. Neither second tracker recovered the main pool in these
games, so their scores cannot be attributed to the recovery branch.

Across all 744 ungated overrides, offline counterfactual checks found six
immediate losses avoided, four introduced, three where both moves lose, and
731 where neither immediately loses. All four introduced losses occurred in
confirmation. In seed 22004 Black the heuristic saved the king on plies 118 and
126, then introduced an immediate loss on ply 128. This is stronger evidence
of inconsistency than a single favorable example. These checks hold the true
pre-move board fixed; they do not simulate a counterfactual full game.

Reconstructing the private history of the motivating seed 22001 Black loss
produced 83,831 feasible boards after one capacity reduction. The reconstructed
pool omitted the actual board and differs from the live 84,517-board pool, so
it is an approximate diagnostic. Nevertheless, the proposed pawn move's
immediate exposure fraction was **8.896%**, versus **0.064%** for the original
king move. The revision's criterion would reject that proposal on this
reconstructed distribution; this is not proof of its behavior on the lost
live sample or of an eventual win.

The risk-gated revision's primary validation finished **8 wins, 1 draw, and
15 losses: 35.4%**, with a paired bootstrap 95% interval of **20.8–45.8%**.
It completed 899 continuation audits and checked 306 proposed overrides,
rejecting 28 and executing 278. There were 48 fallback decisions and no forfeits
or audit aborts. Combined continuation-and-guard work averaged 1.39 ms over
all 947 decisions and peaked at 4.80 ms. Its runtime is affordable, but the
strength result is unfavorable.

In the direct comparison, the guard scored **4 wins and 4 losses against
ungated continuations**. It scored **4 wins and zero losses** in the short-clock
check against the incumbent, with no forfeits in either batch. These small,
separate configurations do not overturn the unfavorable primary result.
At the one-second search-loop budget, the guard lost all four games. All 128
games across the entire study finished without timeout, illegal-move, or
protocol forfeits. These are local clock results, not an arena resource test.

Across its 40 games, the guard checked **460 proposals**, rejected **29**, and
executed **431 overrides**. Every accepted override satisfied the measured
non-increase constraint. Combined continuation-and-guard time peaked at
**5.51 ms**, with no audit aborts. Offline truth checks found that two rejected
proposals would immediately lose while the retained search move survived:

| Game | Ply | Rejected proposal | Retained move | Estimated exposure, original → proposal |
|---|---:|---|---|---:|
| 25003, Black | 66 | `Kg8-g7` | `Rd6-d8` | 0% → 17.01% |
| 25011, Black | 56 | `Kc8-d7` | `g5g4` | 2.86% → 9.95% |

None of the 29 rejections discarded an immediate save on the actual board in
this sample. Both games above were eventually lost. They demonstrate two concrete
tactical corrections, not two additional wins.

The 431 accepted overrides themselves avoided three immediate losses and
introduced three. Two additional reconstructions establish why the average
risk constraint is insufficient even with an exact belief containing truth:

- **25005, Black, ply 80:** the pool has 35 states and contains the real board.
  Both `Kg8-f7` and `Bf8-b4` lose on 5/35 states, so the gate permits the switch.
  On the actual board, moving the bishop exposes the king to a rook on b8;
  the original king move survives. Equal aggregate risk can hide different
  losing subsets.
- **26002, Black, ply 20:** all seven feasible states are reconstructed exactly,
  including truth. The proposed `Rd8-d6` lowers estimated risk from 2/7 to 1/7
  relative to `Kc8-d7`, yet that one losing state is the actual board.

Across all candidates, 60 of 62 king-exposure losses involved an attacker
hidden before the move; 18 occurred during fallback and 29 after belief
approximation. These descriptive counts overlap and do not identify a single
cause. In particular, the two exact-belief examples above rule out explaining
every failure as missing the true board.

## What to test next

The most specific new hypothesis is a **state-by-state override check**: reject
a proposal when any audited state survives under the original move but loses
under the proposal. Unlike the aggregate constraint tested here, this would
not exchange one losing subset for another. It would guarantee that property
only on the audited states, may be overly conservative, and still needs new
match evidence. It was not implemented or credited as a result in this study.

The other useful direction is to evaluate whether opponent likelihoods improve
belief ranking on matched private histories before increasing their influence
on search. Better next-move log loss alone did not establish better hidden-state
weights. The uniform tracker control should remain in that experiment.

All games, including forfeits, remain in the study archive, together with
configurations, frozen source hashes, per-move diagnostics, and complete referee
replays.

## Re-running and inspecting the work

The [compact results](../benchmarks/studies/knowledge-2026-10-20.json) summarize
each fixed plan. The [compressed evidence archive](../benchmarks/studies/knowledge-2026-10-20.json.gz)
contains full games, post-game forensics, prediction and reconstruction
diagnostics, test logs, frozen sources, build manifests, and every match plan.
Packaging verifies each batch's native source and executable hashes against
the appropriate snapshot. Native binaries themselves remain ignored build
artifacts.

For a new local run of the guarded configuration against the default:

```sh
make reference-setup
.venv/bin/python benchmarks/freeze.py results/knowledge-retest
.venv/bin/python benchmarks/reference_match.py \
  --candidate research --opponent research \
  --candidate-root results/knowledge-retest \
  --baseline-root results/knowledge-retest \
  --pairs 12 --seed 25001 --seconds .15 --worlds 256 \
  --base-time 180 --increment 2 \
  --candidate-arg=--continuation-risk-cap --candidate-arg=0 \
  --output results/knowledge-retest-matches
```

Use a new output directory for each run. A repeat is new experimental evidence,
not an expectation of identical timed-search trajectories. The independent
model, uniform control, threat retention, and ungated continuation flags are
documented above. No arena bot was uploaded or activated in this study.

## October 26 follow-up: using predictions for root coverage

Separate Linux diagnostic, not pooled with the Mac games above. The user
requested more work on the opponent model. The unchanged predictor and a new
sampler were audited on all24archived residual-attacker screen games, from
the residual player's private history against the frozen Linux incumbent.
No predictor was fitted. The protocol was saved before running, and all
builds/tests/inference ran on Sketch5 under source and compute locks.

The new sampler reserves half its distinct roots for uniform coverage, samples
the remainder without replacement using modeled weights, and refills uniformly
if modeled support is too small. Its unit masses change the proposal prior;
they are not claimed to be unbiased posterior importance weights. A separate
uniform-action tracker control isolates the predictor from this sampling change.

All native/regression/privacy/fingerprint checks passed. Across646opponent moves,
family-weighted NLL was3.0829versus3.5280uniform (12.6%lower; paired95%difference
[-0.526,-0.361]). Across69queries with more than256shared worlds:

| Proposal | Mean distinct worlds | Actual full-state inclusion |
| --- | ---: | ---: |
| Uniform distinct roots | 256 | 21.17% |
| Original modeled sampler | 193.61 | 15.95% |
| New sampler, modeled tracker | 256 | 23.93% |
| New sampler, uniform-action tracker | 256 | 23.62% |

Inclusion percentages average within paired seed families, then across families.
The new modeled sampler's gain over uniform roots was2.76percentage points,
paired95%interval[-1.01,6.93]; versus the uniform tracker it was0.31points,
interval[-5.70,5.41]. The mechanism gate therefore failed. No matches, confirmation
or default change followed. Proposal p95was5.07ms, but inference was allowed to
finish, so this is not a complete-turn timing result.

The shared pool was valid at116of121queries. Two streams exhausted it, accounting
for five invalid queries; ten other queries had valid support missing the actual
full state. At61of106queries where the shared pool retained truth, the separate
256particle modeled tracker assigned it zero mass. This suggests testing weights
on the broader shared support before increasing reliance on the predictor.
It does not establish that such a change will improve playing strength.

The examples illustrate both sides. In73408Black at ply51, the modeled sampler
included truth in16/16draws versus1/16for the uniform tracker. In73402Black at
ply51, the modeled tracker contained only two wrong hypotheses while the main
pool still held the true one; its sampler found truth in5/16draws versus12/16
for the uniform tracker. These are descriptive examples, not separate tests.

The [completion review](../results/sketch5-opponent-proposals-2026-10-26/completion-review.json)
links the protocol, aggregate results and case audits. Each private inference
stream emitted hypothesis fingerprints before referee truth was joined for the
audit. The corpus had prior analyses and is not an untouched strength holdout.
Shared-support trajectory weighting remains a proposed follow-up requiring a
fresh bounded protocol. Both automations stay paused.

## Designed follow-up: larger modeled belief under the same clock

Status: designed on October 26, not implemented or launched. The user chose
to test a larger separate tracker before the more extensive shared-support
weighting change. The full specification is
[sketch5-modeled-belief-budget-2026-10-26.json](../benchmarks/plans/sketch5-modeled-belief-budget-2026-10-26.json).
The previous diagnostic remains a failed study; these are fresh tests of a
changed hypothesis, not a repeat of its archived streams.

The primary candidate keeps up to **4,096 modeled particles** and allows at
most **250 ms per own turn** for their update. The actual allowance is capped
at 10% of the existing turn budget and fits inside the existing 35% belief
phase. Unused time is not consumed artificially. The main belief cap remains
one million, its reduction ceiling remains 4,096, and search retains the
256-world target, one-second setting and depth-one Stockfish evaluator.
The existing low-clock search downshift and tree reuse remain unchanged;
actual root counts are logged rather than assumed identical across games.

The prior 256-particle diagnostic averaged about 0.79 ms per observation
across the 23 streams with query timings. The 95th percentile of interval
averages was 2.14 ms. These are not per-call tail timings and can include
inactive periods. They suggest testing a substantial capacity increase while
measuring its actual cost. They do not prove that 4,096 particles will be
16 times slower, that 35 ms never binds, or that 250 ms is optimal.

| Diagnostic arm | Particle cap | Maximum model update time | Purpose |
| --- | ---: | ---: | --- |
| S35 | 256 | 35 ms | Small tracker control |
| S250 | 256 | 250 ms | More time alone |
| L35 | 4,096 | 35 ms | More capacity alone |
| **L250** | **4,096** | **250 ms** | **Preselected candidate** |
| U250 | 4,096 | 250 ms | Large tracker with uniform opponent actions |

Every cap also shrinks with 10% of the turn budget. All model arms use the
same distinct-root sampler: half uniform, half modeled, with uniform refill.
A no-model uniform-root reference is included. Particle resampling still
aggregates duplicates, so 4,096 particles does not guarantee 4,096 distinct
boards. Record actual diversity and effective sample size.

The update allowance covers the pending own move, both queued observations,
normalization, resampling and reseeding together. It is not restarted for
each observation. Work and allocation limits are checked inside loops. An
unfinished tracker never masquerades as a current posterior; its roots fall
back to uniform selection. The model cannot restore the main pool in this
study. That keeps recovery changes out of the capacity comparison.

At 180 seconds remaining with +2, the controller permits approximately 7.14
seconds for a turn and 2.5 seconds for the combined belief phase; the model's
ceiling is 250 ms within those limits. At two seconds remaining, its ceiling
shrinks to about 170 ms, and at 0.2 seconds to about 17 ms. Equal budget rules
do not imply equal actual CPU work. Additional model time can affect main
enumeration and subsequent search, which must be measured in live games.

The stages are fixed before new data:

1. **Engineering checks.** Native regressions, exact default-off fixed-work
   parity, analytic trajectory-weight/merge tests, private-input checks,
   deadline and scratch-limit tests, and low-clock accounting. No game may
   start after an integrity failure.
2. **Fresh private-history diagnostic.** Collect 24 frozen-incumbent self-play
   prefixes (12 seed pairs, both color assignments), capped at 120 plies.
   Use both private perspectives, four fixed filter replicas per arm and
   16 root-sampling trials per query. These are not strength games. Full-board
   truth is joined only afterward. The common reference pool runs to
   completion for matched coverage comparisons; this alone cannot validate
   the integrated live controller's timing.
3. **Safety and strength, conditional on the diagnostic.** Only L250 can
   advance: eight short-clock games, then 24 fresh 180+2 games versus the
   frozen incumbent. Require at least 15 points, zero forfeits on either
   side and clean clock/provenance audits. No picking a different diagnostic
   arm if L250 fails.
4. **Confirmation, conditional on the screen.** The unchanged candidate gets
   100 fresh balanced-color games, requiring at least 60 points and a paired
   95% interval lower bound above 50%. Replication and other-opponent checks
   remain necessary before proposing a default change.

The diagnostic must show at least a 10-percentage-point improvement in true
state retention over S250, with a positive paired interval; useful root
inclusion gains over S250 and U250; and at least a two-point root inclusion
gain over uniform roots with a positive paired interval. It also requires
adequate informative coverage, model-work p95 no greater than 100 ms, and
at most 1% deadline/scratch aborts among attempted updates. All comparisons
cluster complete seed families, not individual moves or Monte Carlo draws.
Failures, resets and missing true worlds remain in the record.

Fresh ranges are 80001–80012 for source prefixes, 80101–80104 for safety,
80201–80212 for screening and 80301–80350 for confirmation. The existing
cohorts are used only as development evidence. No thresholds, sizes or
likelihood temperatures will be tuned on the new cohort.

All compute remains on Sketch5, sequential on the existing two physical
cores under source/compute locks and the 8 GiB limit. No GPU is needed.
Planning estimate: roughly 2–4 hours through the initial eligible screen,
then another 3–5 hours for conditional confirmation; measured fresh timings
must replace these estimates. The pilot and confirmation have separate
six-hour hard limits and preserve partial/inconclusive results.

Likelihood-guided ordering is deliberately a later experiment. Changing it
now would obscure whether keeping more hypotheses helped, and ordering alone
does not rescue the current all-or-nothing update when it times out. Both
automations and the user-stopped root128 confirmation remain paused/stopped.

### Larger tracker implementation awaiting remote validation

The user approved proceeding. The implementation is isolated under
`benchmarks/modeled_belief_budget/`, with staged entry point
`benchmarks/run_modeled_belief_budget_study.py --stage all`. The frozen
incumbent is copied and patched only on Sketch5. The new path is explicitly
enabled by `--budget-model --model-particles 4096 --model-cap 0.25`.
Model own moves, all queued observations, normalization, resampling and
reseeding share one accumulated allowance. An unfinished update invalidates
the auxiliary posterior; a subsequent complete, bounded reseed from the
current main pool can restore it. The auxiliary tracker cannot restore the
main pool. Model, main retention, root proposal and search RNGs are separate.

The diagnostic keeps all 12 seed families in its bootstrap frame. A family
without an eligible query contributes zero evidence of improvement; its
missing eligibility is reported, and the registered minimum query/family
gates still apply. The common reference enumeration runs outside each
diagnostic arm's clock, so only the later integrated games measure the
main-update/search tradeoff. These implementation conventions are frozen
before any fresh data. All thresholds and seed ranges stay unchanged.

Remote status is currently unverified because the SSH control socket has
expired. No builds, tests, uploads or games for this study have run yet.
Reconnection is needed for preflight and dispatch; there is no laptop
compute fallback. The paused automations remain paused.

Execution update: reconnected and corrected a stale local SSH socket setting.
Job `sketch5-modeled-belief-budget-v1` started on Sketch5 at
2026-10-27T03:03:45Z and passed preflight at approximately03:06:11Z. The
report is `results/sketch5-modeled-belief-budget-2026-10-26/preflight/summary.json`:
native/model/sampler and statistical-gate checks passed, all seven official
oracle tests passed, eight fixed-work default-off decisions matched, and all
24remaining-clock/increment cases passed. The first fresh prefix game is
80001, role A as Black. The job will collect24prefixes, run the registered
coverage diagnostic, and advance automatically only through passed gates.
This is engineering validation and a running experiment, not evidence of
improved strength. Incumbent defaults and both paused automations stay unchanged.

### Completed larger-tracker diagnostic, October27

The worker exited successfully after24source games and48private streams;
its registered diagnostic gate failed, so it launched no safety or strength
games. Source games had zero forfeits or clock anomalies. Across297queries,
171were informative across all12seed families; reference validity was91.92%.

On queries where the common reference retained truth, seed-family mean true
state retention was34.37% for S250 and60.19% for L250. The25.82percentage-point
gain had paired95% interval[18.67,32.63]points. On informative queries, true
state inclusion in the256-root sample was12.02% for uniform roots,14.04% for
S250,14.58% for L250 and12.95% for U250. L250's gain over S250 was only0.54
points, interval[-0.65,1.75]; it failed the required positive capacity effect
at the search interface. Its gains over uniform roots and U250 did have
positive intervals. These are offline coverage results, not win rates.

L250 model work p95was86.19ms and maximum220.55ms, with zero deadline/scratch
aborts or accounting violations. L35's35ms cap was too tight:13.60% of
attempted updates aborted, and one46.20ms update exceeded the5ms tolerance.
The latter separately failed the cohort-wide clock check; do not attribute
it to L250. Extra time made no sampled-output difference for the small tracker
in this cohort (S250 and S35 matched).

Matched examples and full uncertainty are saved in
`results/sketch5-modeled-belief-budget-2026-10-26/completion-review.json`.
In80001-white from Black's private perspective at ply11, the large tracker
retained truth in all four replicas while S250 retained it in none; its tiny
posterior mass still yielded zero hits in the16root-sampling trials. This
illustrates why storage and selection are separate bottlenecks, without
proving a causal game loss. The next proposed direction is selecting useful,
diverse roots from the larger retained belief under the same budget, plus a
separate review of tight-cap abort cleanup. No successor was implemented or
launched, no gates relaxed, and no defaults or automations changed.

## October27: clock-scaled4096-root strength study

The user requested the larger modeled tracker plus broader search scaled to the
clock. The existing Adaptive controller already sets its target from remaining
turn time and measured construction cost. This study changes its ceiling from256
to4096; it keeps the250ms/10%turn auxiliary model cap,35%belief allocation,
Stockfish depth1, one-second iterative search setting and total turn policy.
Extra telemetry records target, available time and pre-update cost estimate.
No new move-ordering, recovery or predictor changes are bundled.

The prior diagnostic remains failed. Its true-board-inclusion gate is not a
requirement for this new user-authorized strength test. Engineering checks and
8short-clock safety games precede24normal-clock games against frozen Linux
Adaptive;15points and clean audits permit conditional100fresh confirmation.
The protocol is `benchmarks/plans/sketch5-clock-breadth-2026-10-27.json`.
Safety/screen/confirmation seeds are80401–80404,80501–80512,80601–80650;
all pairs play both colors. Maximum132games. No defaults or automations change.

### Completed clock-scaled4096-root screen

The experiment completed normally on October27at06:00UTC. Safety passed5/8
points with clean audits. The normal180+2screen scored7.5/24(7W/1D/16L),
zero forfeits/clock anomalies, failing15points; no confirmation launched.
Broader search was actually exercised:449decisions exceeded256roots and89
reached4096. Candidate fallback250/977(25.6%) versus incumbent67/972(6.9%).
248candidate fallback decisions followed main pool depletion; only2came from
search deadlines. Main depletion occurred in13games,12losses. In128depleted
moves the auxiliary tracker remained valid but could not restore main support
under the frozen protocol. Example80501Black failed the main update on ply15
with176seconds still on clock and4096valid auxiliary states; it remained on
fallback afterward. These are observed mechanisms and correlations, not a
matched-position causal estimate of broad search. Candidate and opponent paths
differ. searchSeconds includes construction, so do not add those metrics.
Completion review saves both private observations and representative win/loss
examples. No successor launched; both automations remain paused.

## October27: checked transfer from surviving auxiliary particles

Code review confirms main observation enumeration is transactional, but a
failed reduced-pool50msretry sets a permanent depleted flag. Future observations
are skipped by the main pool while the independent budget model can continue.
In twelve of thirteen original depletion events, the model still had roughly
4096validstates; one empty-model event offers no such recovery.

The user approved a new opt-in recovery path. It verifies complete latest
private-update serial, current view, side/phase, identical legal action sets,
finite positive normalized mass and <=4096states before atomic main replacement.
It discards the old search blueprint. A100ms/5%turn ceiling and50mssearch reserve
bound transfer work inside the old total turn budget. Existing updater/retry,
model cap, breadth controller and Stockfish settings are unchanged. This is an
approximate-support recovery hypothesis, not proof that the true board survives.

All13archived failures are engineering injection cases; inference receives only
private views, executed own moves and clocks. Referee truth audits happen after
inference. Independent official action-set/observation checks and fresh80701/
80801/80901safety/screen/confirmation ranges are in the saved protocol. No prior
failed study is reclassified, and no default or automation is changed.

### Auxiliary recovery launch validation

Remote preflight passed native/model/transfer regressions, official private-view
and legal-set audits,16disabled parity decisions and32clock cases. In the13
preregistered injected failures,12transfers resumed search (24–41ms); the one
invalid auxiliary model was rejected. These are engineering results only. Raw
exact-FEN truth-membership checks were false in all13cases; restored consistency
does not establish truth retention or decision quality. Short-clock safety
completed6/8points, zero forfeits or clock anomalies, with no successful natural
recovery (three invalid-model attempts). The existing all-stage worker entered
the fresh24-game180+2screen at06:52UTC, starting80801Black. No default, source
upload or automation change followed launch. See launch-review.json.

### Auxiliary recovery completed screen

Fetched October27at18:06UTC: job completed07:44UTC, exit0. Normal-clock
screen13.5/24(13W/1D/10L), zero forfeits or clock anomalies; fails15points,
so no confirmation. Seven natural transfers in five games resumed search,
max75.86ms. Candidate22/969fallbacks(2.27%); opponent75/970(7.73%). Prior
no-transfer broad-search cohort250/977fallbacks and7.5/24points used different
seeds, so comparisons are descriptive rather than causal. Recovery games
scored1/5; these were already failure-prone situations, not randomized groups.

Private evidence:80804Black recovered4096states atply25 and expanded76966main
states at27 before winning.80807Black recovered3721states at33, shrank to7at45,
then both trackers emptied at47with147seconds remaining; fallback continued.
80812White recovered at22and100and lost without fallback. Thus recovery restores
computation but does not guarantee sufficient coverage or decision quality.
390fetched locked files matched hashes;80excluded files rely on remote lock
verification performed before/after every game. Completion review preserves
scores, private observations, event timings and all failures.

A proposed next isolated comparison keeps4096particles and checked recovery
while returning the search-world ceiling to256. It needs fresh protocol/seeds;
no successor, default change or automation resume occurred during this check.

## October27: user-requested100-game recovery evaluation

After seeing13.5/24points, the user requested100games. A separate prospective
protocol retains the exact tested recovery binary/model/4096-root ceiling and
uses50fresh81001–81050color pairs at180+2. The old24-game gate remains failed;
its outcomes will not be pooled. Existing safety/preflight are reused because
configuration is unchanged; the new runner verifies hashes and statistical
gates, retains failed outcomes, and caps runtime at12hours. Prior game times
project3.66hours. Criteria remain60points and paired95percent lower>50percent,
with replication/other opponents required before any default proposal. The
256-root suggestion remains untested and separate. Automations stay paused.

Later status correction (October 28): this 100-game extension was prepared but
never dispatched. It remained on hold when work shifted to anytime search;
there is no 100-game result. The subsequent anytime and adaptive-time variants
each completed separate 24-game screens. See the
[reconciled inventory](4096-experiment-inventory-2026-10-28.md).
