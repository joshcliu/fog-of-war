# Danger-weighted world sampling


## November 7: uniform-128 screen completed below advancement

The full Mac parent comparison finished at **11.5/24: 9 wins, 5 draws, 10 losses**,
with zero technical failures. Independent terminal review passed all 24 raw
games, source identities, commands, clocks, corruption controls and compatibility
checks on 122,876 sampled private root boards. No Linux evaluation is selected
by this result and no default changed.

The complete private telemetry census counted 1,124 candidate decisions: 1,107
search decisions and 17 empty-belief emergencies (12 unfinished and five
finished-empty). The parent searched on all 1,123 of its decisions. Median search
roots rose from 32 to 128 while median solver iterations fell from 608 to 192;
median tree sizes were similar (7,486 versus 7,425 nodes). This describes a
breadth/optimization tradeoff under the same 8,192-node cap. The bots follow
different histories, so it does not causally assign the strength result or belief
losses to one statistic. The earlier scalar surrogate improvement did not
translate into advancement in this game cohort.

Evidence: [terminal audit](../results/macos-uniform128-screen-review-2026-11-07-v1/gate.json),
[all-game telemetry inventory](../results/macos-uniform128-screen-2026-11-07-v1/coverage-retrospective.json).

## November 7, 03:33 UTC: safety audited; full parent screen launched

Uniform 128 completed all eight capped safety games: one win, six move-limit
draws and one loss, zero forfeits or technical failures. There were 14 candidate
emergency decisions in two short-clock games, all with empty current belief;
the four normal-clock games had zero emergencies. Every normal-clock game
used more than 32 search roots. These outcomes meet the declared safety and
activation gates, not a strength criterion.

An independent terminal review reconstructed all eight games and clocks,
checked frozen commands/source/native identities, rejected all 20 deliberately
corrupted records, and verified that every one of 33,433 sampled root boards
reproduced its player's actual private observation. The audit passed. This
does not certify that the retained belief contains the actual hidden state.

The separate 24-game Mac strength screen has now started: 128 versus 32 roots
on the exact same combined-correctness/catastrophe-shortcut parent, both using
180+2 clocks, 262,144 belief capacity, 8,192 tree nodes, and unchanged dynamic
timing. Fresh seeds 72550101–72550112 are played in both colors, with opponent
RNG offset 1,000,000. No expansion-statistics repair is included. The pregame
harness and 20 reviewer corruption controls passed; the first game is active.
All 24 must finish unchanged, followed by the registered terminal review.
At least 15 points and clean audits qualify a fresh Linux preflight/evaluation;
no local score meets the Linux five-opponent goal or changes a default.

Evidence: `results/macos-uniform128-wire-review-2026-11-07-v1/gate.json`,
`benchmarks/plans/macos-uniform128-screen-2026-11-07-v1.json`, and
`benchmarks/plans/macos-uniform128-screen-review-2026-11-07-v1.json`.

## November 7: uniform 128 selected for controller validation; safety running

The registered cheap-coverage diagnostic completed all 11 private pools and
64 sampling repetitions per pool. Its contracts and closed-artifact review
passed, with all 1,066 pinned hashes unchanged and no engine errors. On the
five large pools, mean scalar decision regret was 0.0055184 for uniform 32,
0.00041075 for uniform 128, and 0.00023709 for structured 128. Uniform 128
reduced aggregate error by 92.6% and passed its declared breadth gate.
Structured 128 improved aggregate error further but improved only two of five
cases, with three ties, below the required three. It is not selected. These
are small reused development pools and a depth-one scalar reference, not a
win-rate estimate, posterior calibration, or proof of game strength.

The selected uniform-128 setting then passed a separate full-controller
diagnostic on the unchanged combined-correctness plus catastrophe-shortcut
parent. All 21 processes passed: adapter contracts, two matched default-off
parity pairs, and eight parent/candidate timed pairs spanning all four earlier
private-history contexts at 180 and 20 seconds remaining. The two larger
contexts retained 99 and 256 worlds. Their enabled decisions searched 99 or
128 roots and reached a first policy checkpoint in 0.109–0.122 seconds,
versus 0.031–0.038 seconds for 32 roots. All enabled decisions used search,
with zero emergencies, unchanged tree caps and turn budgets, and clean
private legality/guard/UCI checks. The small 23- and 1-world contexts still
searched their full available sets. The closed record/hash review passed.
These contexts were re-rooted at archived private samples; this does not
validate long-running belief maintenance.

The opt-in adapter is `benchmarks/misty_root_breadth/adapter.py`; only a new
strategy instance's root limit changes, through `--search-roots128`.
Frozen sources, persistent belief capacity, timing, tree cap, and defaults
are unchanged. The unsuccessful expansion-statistics feature is not included.
Eight separately registered safety games are now running, with four 15+.5
and four 180+2 games, balanced colors, capped at 80 plies. They require clean
clocks/provenance, activation in every normal-clock game, and no candidate
nonempty-belief emergency. An independent terminal review and a new strength
protocol are required afterward; there is no automatic strength batch.

Evidence:
- `results/macos-tactical-coverage-diagnostic-2026-11-06-v1/gate.json`
- `results/macos-uniform128-controller-2026-11-07-v1/gate.json`
- `benchmarks/plans/macos-uniform128-wire-safety-2026-11-07-v1.json`

The closed expansion-statistics screen also helps separate failure modes. It
finished 13/24 (11W/4D/9L), below advancement, and passed independent replay
review. Its candidate used search on all 1,005 decisions, with no empty-current
beliefs or emergencies; 347 decisions retained over 1,000 worlds and 100 over
32,000, while the median search sample remained 32. Its parent used 27 emergency
decisions, 22 on finished-empty beliefs, on different game trajectories. These
counts do not establish a causal reduction in exhaustion or stronger play.
See its `coverage-retrospective.json` for all 24 games and input hashes.

The two most recently closed Linux games fetched without score filtering show
both problems: `72120510-black` went from 48,309 current worlds at ply 75 to
four unfinished-empty updates and emergency choices at plies 77–83;
`72120309-white` searched every turn, ending with all 21 retained worlds
showing danger for every action. More search roots cannot help an empty-current
update; sampled final danger does not prove an earlier loss was unavoidable.
The private-only tail review is
`results/coverage-followup-2026-11-07/remote-private-tail-review.json`.

## November 7: root initialization must be included in the next integration gate

Read-only inspection of the frozen combined parent finds that
`src/fow_chess/cfr/gt_cfr.py` first allocates every root, then expands and seeds
each nonterminal root (lines 1744–1786). The first regular bounded policy
checkpoint is after the first solver iteration (line 2134).
`src/fow_bounded.py` clears the saved solution on solve entry and can return a
saved policy on `BudgetExpired` only after a checkpoint exists. Increasing the
root count can therefore increase work before the first usable checkpoint.
This is a source-level failure possibility, not an observed failure of the
unexecuted 128-root candidate.

The registered scalar coverage diagnostic remains unchanged. If it selects a
design, the separately registered whole-controller comparison must measure
time to the first checkpoint, completed root initializations, tree-cap stops,
retained-policy use, and emergency decisions, charging sampling and
initialization to the same turn budget. Better sampled action estimates alone
will not qualify a playing candidate. No frozen source, feature default,
registered threshold or running batch was changed for this inspection.

## November 6: cheap tactical coverage diagnostic registered

The user's renewed proposal is to avoid spending scarce search on many
strategically similar safe worlds while missing distinct dangerous possibilities.
A new isolated implementation is prepared in
`benchmarks/misty_tactical_coverage/sampling.py`, with runner `study.py` in the
same directory. **It has not executed and is not imported by any playing bot.**
Its protocol is
`benchmarks/plans/macos-tactical-coverage-diagnostic-2026-11-06-v1.json`.
The current local strength screen and its terminal review have priority.

This changes the earlier design in two concrete ways: the scan calls no
Stockfish, and it selects one representative from each of up to 128 small
equal-size strata, instead of eight roots from each of four large score strata.
It compares uniform 32, uniform 128, and structured 128 roots. The temporary
uniform proposal contains at most 1,024 worlds, rounded down to a multiple of
128. Features are pre-move king-ring attacks, attacked own nonpawn pieces,
advanced enemy pawns, and opponent king location. The features group plausible
worlds; they do not assert that a move is safe or a world more likely.

Sorting those signatures produces equal-size groups. Each contributes one
independent uniform sample, preserving every proposal member's inclusion
probability. If the 150-ms preparation allowance expires, the sample comes from
the **same** proposal pool, not an independently redrawn fallback. The final
random draw occurs only after deciding between completed grouping and timeout.
This preserves marginal inclusion 128/N despite pool-dependent completion,
without attaching unsupported nonuniform weights to the current solver. It
does not make nonlinear CFR strategies unbiased or recover lost belief states.

All 11 original private source pools from the archived broad-guard audit are
included. Five contain at least 256 worlds, including four 1,000-world pools.
They are reused development inputs, not held-out strength evidence. Private
observations and legal actions are revalidated. Exact small-population inclusion,
geometry, duplicate rejection, census and injected timeout checks precede 64
sampling repetitions per pool. A full depth-one action-value table on each
retained pool is computed afterward only as a scalar measurement reference.
No referee truth or actual opponent move is used in sampling or scoring.

The declared breadth gate requires at least 20% less aggregate surrogate
decision regret for 128 uniform roots than 32. Structured sampling must also
improve 128 uniform by at least 10%, improve at least three of the five large
pools, avoid a greater-than-.01 per-case increase, and meet preparation timing
and completion gates. Every timeout sample counts. At most one design may
qualify further full-controller budget and safety work; no games launch from
this diagnostic. In particular, a better scalar sample can still lose strength
if its extra root initialization leaves too little useful search time.

The new code has received source inspection and syntax parsing only. Existing
negative sampling results below remain unchanged; no coefficients or old gates
were adjusted, and the frozen beliefs, search code, defaults and arena submission
remain unchanged.

The user proposed retaining broad random coverage while giving dangerous
compatible worlds more sampling weight. This is a search-allocation hypothesis,
not evidence that those worlds are more likely. Static Stockfish value and
opponent trajectory likelihood must remain separate concepts.

## Current implementation and related work

`LedgerEnumerator.sample_root_fens` selects distinct retained worlds uniformly.
The Misty solver separately supports opponent-reach weights in its Resolve
gadget. Its v1.6 profile already inherits `severity_boost=8.0` from `FAITHFUL`,
through v1.1–v1.5. When iterative Resolve is active, the solver multiplies a
followed world's weight by `1 + 8 * max(0, opponent_value)`. This changes the
solve weighting, not the root proposal distribution or the retained belief.
Neither setting was changed for this investigation.

Correction, November 4: the earlier version of this note mistakenly described
severity weighting as disabled. Zero is the field's generic default, but is not
the inherited value in the frozen v1.6 profile. The source chain is
`engine_profile.py` lines 449, 492, 577 and 648 in the frozen Mac runtime;
`cfr/gt_cfr.py` reads the setting at line 1825 and applies it in the iterative
gadget. This source audit does not change any previously measured sampling result.

[Obscuro Appendix C.3](https://arxiv.org/html/2506.01242v2#A3.SS3) mixes uniform
opponent-infoset weight with blueprint opponent reach. That distribution is
different from Stockfish danger weighting. Its full-support statement about
Resolve does not guarantee that a finite pruned belief retains the true state.

## Completed local diagnostic

Protocol: [macos-misty-danger-sampling-2026-11-03-v1](../benchmarks/plans/macos-misty-danger-sampling-2026-11-03-v1.json).
Implementation: [probe.py](../benchmarks/misty_danger_sampling/probe.py).
Results: `results/macos-misty-danger-sampling-2026-11-03-v1/`.

All 12 registered processes completed, with 80 source/input hashes unchanged,
peak process-tree RSS 494 MB, no engine failures, and no discarded cases.
The completed-artifact audit is `completion-audit.json` in that output directory.

Cases were selected by recorded support and exposure metadata, without looking
at outcomes: three historical games from each opponent-family/color group,
using the latest eligible decision after ply 20. Each previous retained support
was completely recorded in the roots. Replaying our own move and filtering by
our two subsequent private observations reproduced the next support exactly.
All legal sets and every recorded king-risk count matched. No referee board or
actual opponent move entered scoring. These are reused development histories,
not held-out games or a full posterior reconstruction.

We scored all 894 reconstructed worlds with frozen depth-1 Stockfish. All were
orthodox-valid in this sample; the registered neutral treatment of invalid
worlds was not exercised. The fixed priority was

`h(b) = 1 + 4 * (1 - value(b)) / 2`

and the proposal was `q(b) = 0.5/N + 0.5*h(b)/sum(h)`.
The evaluated estimator used 32 independent draws **with replacement** and
weight `1/(N*q(b))` to estimate uniform-reference immediate king exposure.
Exact variance was calculated for every legal action, plus 300 descriptive
sampling repetitions per case. This scalar estimator is not an implemented
correction for CFR, Resolve or without-replacement selection.

| Measure | Result |
| --- | --- |
| Mean variance ratio versus uniform with replacement | 0.97748 (2.25% reduction) |
| Cases with reduced variance | 6/12 |
| Registered mechanism requirement | at least 10% reduction and 8/12 improved |
| Mean ratio versus 32 distinct uniform roots | 6.056 |
| Expected distinct roots in weighted 32 draws | 20.9–29.4 |
| Median projected scoring time for 256 worlds | 30.8 ms |
| Largest naive exposure bias if correction omitted | 5.08 percentage points |

The mechanism gate **failed**. No sampler is integrated and no strength games
are authorized by this diagnostic. The scoring estimate excludes startup,
reconstruction and any full search; it is local Mac timing, not Linux timing.

The distinct-root comparison is especially unfavorable because these retained
sets contain only 34–178 worlds. Near-census uniform sampling is much better
than repeated draws. That result must not be extrapolated to a 262,144-world
pool. Even against the matched with-replacement baseline, however, static value
provided only a small average improvement. Most scores within a position were
similar, so the final largest/smallest sampling-weight ratios were only
1.05–1.51. Increasing coefficients on these same cases would be parameter tuning,
not new evidence.

## Structural follow-up design (subsequently executed below)

The structural question is whether importance sampling can preserve distinct
roots and useful coverage without duplicating work. Before any game test:

1. Draw at most 256 proposal worlds uniformly without replacement.
2. Score them with the same fixed bounded danger function. Divide them into four
   score strata, with deterministic ties; sampling *within* every stratum remains
   uniform. A score stratum is not a deterministic top-k retained belief.
3. Allocate the unchanged 32 root slots proportionally to the existing mixture's
   mass in each stratum, enforcing capacity and at least one slot per nonempty
   stratum. Use largest remainders, not tuned quotas.
4. A sampled root in stratum s receives reference weight
   `stratum_size / (proposal_size * sampled_from_stratum)` for scalar estimates.
   This preserves the proposal pool's uniform expectation while keeping roots
   distinct. Averaging over the uniformly sampled proposal pool preserves the
   full retained-pool expectation. This is not yet a CFR correctness claim.
5. Compare against both uniform distinct roots and equal-budget stratified
   control on different source games. Charge all scoring against the turn clock.
   Test weight plumbing in the gadget, root-value extraction and guard before
   any solver integration. Never change persistent belief pruning in this test.

This follow-up distinguishes a bad sampling implementation from a weak danger
signal; it must not silently reverse the failed V1 gate. An action-conditioned
threat score is a separate hypothesis if static value remains uninformative.
The current running Linux cohort remains frozen and takes precedence for remote
compute. All original multi-opponent strength requirements remain unmet.

## Completed distinct-root follow-up

[Protocol](../benchmarks/plans/macos-misty-stratified-danger-2026-11-03-v1.json)
and [implementation](../benchmarks/misty_danger_sampling/stratified.py) freeze the
same danger formula while changing the sampling structure. Output:
`results/macos-misty-stratified-danger-2026-11-03-v1/`.

All 13 processes passed: one allocation/expectation contract and 12 private
positions with 1,890 reconstructed worlds. Both colors of every numerical game
seed used in the first diagnostic were excluded. The resulting eligible sample
contains eight Black and four White positions; it is not a balanced-color
strength evaluation. All 82 source/input pins were unchanged, peak RSS was
495 MB, and all legal-action exposure tables matched the recorded private tables.
The contract exhaustively verified estimator mean and variance for uneven
strata, plus 52 allocation cases including small populations and capacity limits.

Every draw contains 32 distinct worlds with reference weights summing to one.
Eleven supports fit entirely in the 256-world proposal pool. The remaining
386-world case uses 128 fixed-seed pools and the law of total variance; only
that case's conditional-variance average is a Monte Carlo approximation.

| Measure | Result |
| --- | --- |
| Mean variance ratio versus uniform distinct sampling | 0.94158 (5.84% reduction) |
| Cases improved versus uniform distinct sampling | 7/12 |
| Mean ratio versus uniform allocation across score strata | 0.99932 (0.068% reduction) |
| Cases where danger weighting changed the allocation | 4/12 |
| Median projected proposal-scoring cost | 13.9 ms |
| Mechanism gate | Failed |

The registered gate required at least 10% improvement versus uniform distinct
sampling, 8/12 improved cases, and at least 2% extra improvement versus the
stratified control. All three efficacy conditions failed. Danger priority itself
added almost nothing beyond distributing samples across score strata. This does
not establish that arbitrary stronger weighting would help. No coefficients will
be tuned on these histories and no static-danger sampler is integrated.

The original with-replacement failure is preserved. The structural follow-up
does not turn it into a pass, and neither diagnostic establishes a game-strength
gain. Future action-conditioned threat or value-disagreement scoring would be a
separate hypothesis with new data and an explicit solver-weighting contract.
For now the live, already registered Linux cohort has priority.

## Concurrent Linux cohort

At 00:45:23 UTC on November 4, PID 1500034 for
`sketch5-misty-early-guard-screens-v1` was verified present and running.
Live status showed three clean short-clock safety games: early-only 1.5/2 and
shield 0.5/1; captor unstarted, strength games zero. Two closed early-only game
artifacts were fetched and showed zero forfeits/clock errors. Safety scores are
not evidence of tournament strength. No source upload or default change occurred.

At 00:52:39 UTC the same PID was verified live, with six clean short-clock
safety games reported: early-only 1.5/2, shield 1.5/2, captor 1/2. No strength
games have finished. A read-only audit checked all accepted moves, deadlines,
memory limits and candidate early-risk tables in the first five closed games:
`results/misty-early-guard-review-2026-11-03/closed-safety-audit-005.json`.

The captor Black safety game 1851301 provides a useful activation example. At
plies 17 and 67 the main enumerator had unfinished, currently empty support.
Private emergency moves were selected; ordinary search resumed at plies 19 and
69 with 64 and 301 current worlds. At ply 67 the shield changed f7–f5 to g6–g5,
preserving the blocker on the king's rank against an unknown ray. The inferred
captor on f3 did not require a further change. This verifies a policy activation
and subsequent search recovery, not that the shield saved the game or that the
new policy is stronger. The game drew at the short safety horizon.
# November 7: decision-sensitive sampling and support loss are different problems

The source review of pending retention and the running uniform-128 comparison
remain separate. No new sampler or retention policy is selected by this
literature review, and no live validation decisions are used for feature tuning.

[Poupart, Ortiz and Boutilier, UAI 2001, Sections 3.2 and 3.5](https://arxiv.org/pdf/1301.2305)
study sampling for decision quality, including an adaptive sample count and
conditioning proposals on observations. Their analysis assumes an available
value function and specified transition/observation probabilities. The useful
principle is to spend samples distinguishing competing policies. Their bounds
do not certify our approximate two-player solver or its uniform retained-state
distribution. Observation-conditioned proposals also need the corresponding
weight correction; a tactical danger score is not an observation likelihood.
Their adaptive stopping analysis also accounts for repeated looks at the
samples. A future adaptive-root probe must not treat an ordinary fixed-sample
confidence interval as valid after inspecting it repeatedly and stopping early.

[Sunberg and Kochenderfer, POMCPOW, Section 4.2](https://arxiv.org/html/1709.06196#S4.SS2)
use observation-density weights to address belief collapse inside search trees
with continuous observations. Our deterministic, discrete private observations
have a different failure mode: capped historical support can be lost before
root sampling. Reweighting surviving boards cannot recreate missing boards,
and borrowing POMCPOW's weights alone would not solve a finished-empty tracker.

[Lim et al., particle-belief approximation, Section 4.2.2](https://arxiv.org/html/2210.05015v3#S4.SS2.SSS2)
make their error analysis depend on bounded importance-weight ratios and the
planning horizon, rather than directly on the number of possible states. They
require absolute continuity of the target relative to the proposal. This
supports rejecting a universal rule such as sampling a fixed fraction of all
possible boards; it does not establish that 32, 128 or any particular count is
adequate for this implementation.

Our resulting design interpretation, not a paper reproduction: a future
decision-sensitive sampler should distinguish action-value vectors, rather
than rank boards solely by a single position score. Two equally bad worlds can
require different defensive moves; two very different position scores can
still favor the same move. Preserve a uniform component and known proposal
probabilities if oversampling exceptional scenarios, and evaluate any weighting
at the solver boundary rather than assuming it is harmless. Retention needs an
additional criterion: worlds that are equivalent for today's action can yield
different observations tomorrow. A current-action coreset is therefore not a
justification for deleting those worlds from persistent history.

The immediate sequence stays unchanged: finish and audit the registered breadth
screen, verify pending-queue instrumentation, then measure transfer rejection
and backlog by event endpoint. That will separate support preservation from
search sampling before choosing a retention experiment. Earlier structured and
danger-weighted failures remain negative results, not opportunities to retune
their already used cases.

