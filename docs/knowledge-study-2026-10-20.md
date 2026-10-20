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
