# Belief sampling, tactical risk, and opening exploitation

This study compares our native C++ Adaptive Fogitos with our strict Obscuro
reconstruction, then tests challengers. These are our implementations, not the
authors' executable. All experimental switches remain off by default.

**Decision:** keep the original C++ Adaptive as the incumbent. King-stratified
retention's 7–1 screen became **11 wins, 3 draws, 10 losses** in confirmation.
That is 52.1% of the points, with a paired bootstrap 95% interval of 37.5–68.8%.
This experiment does not establish an improvement.

The study contains **80 official-referee games** and **96 offline reconstructions
of 16 recorded histories**. These are different units of evidence; repeated
reconstruction seeds are not extra matches.

## Experimental design

The incumbent was frozen from commit `2c28db3`. Frozen snapshots contain the
native executable, pinned Stockfish 14, complete native sources, build
manifests, and hashes. The source files in each snapshot were checked against
its executable's build manifest. No match switched binaries midway through a
batch.

Normal-clock games use the unmodified MIT subprocess referee, 180 seconds plus
2 seconds per move, a 0.15-second main-search-loop ceiling, a 256-root target
(except the explicit 64-root experiment), and a one-million-position capacity.
Construction and belief tracking are outside the main-loop ceiling and are
included in the real game clock. A target is not a limit on carried search
roots. Both sides have the same resource settings except the named intervention.
These are local Mac matches without the arena's CPU and memory isolation.

The first comparison uses four paired seeds, 11001–11004. Screening uses four
paired seeds, 12001–12004, per variant. Pairing reverses colors; it does not force
identical trajectories. Thread scheduling also makes timed searches
nondeterministic despite fixed RNG seeds.

King-stratified retention was selected for a separate 12-pair confirmation on
seeds 13001–13012. All 24 games are retained regardless of intermediate results.
Both sides in confirmation use the **same frozen executable**, with only the
candidate's retention switch enabled. This avoids attributing a difference
between compiled versions to the feature.

Screening overlapped some compilation and offline diagnostics. A secondary
offline audit also overlapped the beginning of confirmation; it was interrupted
after four completed games, with the next game potentially already running,
and queued to resume after the matches. The report therefore includes both the
complete confirmation and a sensitivity analysis omitting its first three seed
pairs. That exclusion was recorded before the remaining results, and no games
were removed from the archive.

Each playing bot receives only the official private observations and clocks.
Hidden boards are used **after games** by the analysis tools. The native
`--probe belief-audit` endpoint is an offline diagnostic, never part of the live
protocol.

## Interventions

1. **King-stratified fresh roots (`--king-roots`).** Partition feasible boards by
   enemy-king square, give each nonempty partition at least one sample when the
   budget permits, then allocate the remaining slots approximately in proportion
   to partition size. Sample uniformly without replacement within partitions.
   Inverse-inclusion weights correct the fresh-root prior, including its
   uniform and blueprint components. Carried-tree reach/gift calculations remain
   unchanged. This preserves a linear fresh-prior estimate; it does not make the
   nonlinear subgame solution unbiased or establish a Bayesian posterior.
2. **King-stratified emergency retention (`--king-retention`).** Use the same
   coverage rule when shrinking the feasible-state pool. The pool is a support
   set, so retained states do not carry posterior weights. This intentionally
   changes the approximation. Deadline exhaustion falls back to uniform
   retention. Checkpoint recovery remains disabled.
3. **Immediate-risk guard (`--risk-guard 0.05`).** After search, sample up to 512
   feasible boards and measure each move's immediate king-exposure fraction.
   If the selected move exceeds the smallest fraction by more than five
   percentage points, choose the highest search-utility move within that band.
   The audit has a 30 ms ceiling and the existing turn deadline; an interrupted
   audit does not partially change the move. These fractions are not calibrated
   probabilities. This is an experimental override of CFR's policy, not a safe
   subgame-solving guarantee.
4. **Smaller fresh-root target.** Change the target from 256 to 64, retaining all
   other settings. Carried roots can still exceed either target.
5. **Queen-probe opening (`--queen-probe-opening`).** As White, request `c2c4`
   followed by `d1a4`, only if each move is legal according to private
   observations. When an override changes the chosen action, discard the
   unexecuted search blueprint but retain actual private history and the
   feasible-state pool. Black and subsequent White turns use normal Adaptive.
   This is a targeted opening experiment, not a new equilibrium algorithm.

## Completed screening

Scores are from the candidate's perspective; a draw is half a point.

| Candidate / opponent | Wins | Draws | Losses | Score |
|---|---:|---:|---:|---:|
| Adaptive / strict reference | 5 | 0 | 3 | 62.5% |
| King-stratified roots / incumbent | 4 | 0 | 4 | 50.0% |
| King-stratified retention / incumbent | 7 | 0 | 1 | 87.5% |
| Immediate-risk guard / incumbent | 1 | 2 | 5 | 25.0% |
| 64-root target / incumbent | 5 | 0 | 3 | 62.5% |

Three of the baseline comparison's wins were strict-reference capacity
forfeits, verified in its stderr. Adaptive scored 2–3 in normally completed
games. Thus the baseline comparison supports its operational robustness, not
superior search quality. No screening challenger forfeited.

The retention screen is encouraging but selected from several small batches.
Three of its seven wins occurred without any reduction; these cannot be credited
to the retention intervention. The guard made only four overrides across 301
completed audits, so its batch score also cannot establish that overrides caused
all five losses. The separate confirmation is the relevant evidence for deciding
whether to promote retention.

## Confirmation and clock checks

| Comparison | Wins | Draws | Losses | Score | Paired bootstrap 95% interval |
|---|---:|---:|---:|---:|---|
| Retention / incumbent, all 12 fresh pairs | 11 | 3 | 10 | 52.1% | 37.5–68.8% |
| Same, omit first three pairs for load sensitivity | 9 | 2 | 7 | 55.6% | 33.3–75.0% |

Neither comparison establishes superiority. These bootstrap intervals have few
independent pairs and are descriptive; neither are arena Elo estimates nor
multiple-comparison-adjusted claims. The original default remains unchanged.

At **2 seconds plus 0.05 seconds per move**, both retention and guard variants
went 4–0 against the weak capture baseline, without timeout, protocol, or illegal
move forfeits. Retention's 41 decisions peaked at **0.1005 s**, with eight
fallbacks. The guard's 72 decisions peaked at **0.1122 s**, with 17 fallbacks;
its maximum completed risk audit took **0.000372 s**.

These are clock smoke tests, not strength evidence. The retention batch never
needed a reduction, and the guard batch made no overrides. They therefore do not
exercise every new branch; structural checks cover sampler deadlines and forced
guard changes separately.

## Opening probe and control

The final experiment uses four fresh seeds, 15001–15004, with the candidate
always White. Both sides use the same frozen opening-enabled executable;
the control leaves the opening switch off. Resource settings match the normal
180+2 tests.

| White strategy / incumbent Black | Wins | Draws | Losses |
|---|---:|---:|---:|
| Force `c4`, then `Qa4` | 3 | 0 | 1 |
| Unchanged Adaptive | 4 | 0 | 0 |

All four probes continued `1. c4 d5 2. Qa4 c6 3. cxd5 Nf6`. The incumbent
blocked the queen's diagonal with `...c6`; none produced an immediate opening
win. The full games lasted 60–96 plies. The paper's example trap therefore did
not transfer to this opponent under these settings. Four White-only games per
configuration cannot establish an overall strength difference, but they provide
no reason to adopt the forced opening. Black's predictable first move alone was
not enough to exploit it.
[Obscuro, Appendix E.6](https://arxiv.org/html/2506.01242v2)

The probe also reached depleted-belief fallback in three games: **36 of 160**
White decisions used fallback, versus **0 of 175** in the control. Its one loss
occurred during fallback. These changed trajectories suggest that opening
choices should be assessed for later belief-tracking difficulty as well as
tactical pressure; the small timed experiment does not isolate the cause.

## What the games reveal

### Exact knowledge can still leave unavoidable risk

In baseline game **11003, Adaptive White, ply 69**, `Kf2-e1` exposed the king to a
hidden rook on h1. Offline reconstruction matched the live count of **13**
possible boards and included the true board; the live search also had 13 actual
roots. Every legal move lost immediately on at least one of those 13 boards.
The chosen move tied for the smallest unweighted exposure fraction, **1/13**.
There is no evidence that adding more sampled roots would fix this particular
decision. A move that is safe on the referee's true board need not be
identifiable as safe from the player's information.

### Some decisions merit better risk estimates, but a guard is insufficient

In baseline game **11003, Adaptive Black, ply 108**, `h4h3` left its king on g3
exposed to a hidden queen on b8. Reconstruction was exact, contained the true
board, and matched the live count of **18,669** possibilities. The selected
move exposed the king in **12.41%** of those boards; `Kg3-h3` did so in **6.20%**.
This motivated the guard experiment. It does not prove the alternative had a
higher long-term win probability.

In baseline game **11004, Adaptive White, ply 183**, `Kh2-h3` met a hidden bishop
on f5. A capacity-only reconstruction gave exposure fractions of **23.16%** for
that move and **3.64%** for `Kh2-g1`. This reconstruction had already sampled
states: although its count matched the live count and it contained the true
board, it is not claimed to be the identical live sampled set.

In the guard screen, **three of five losses occurred during depleted-belief
fallback**, when the guard had no usable belief to audit. It cannot solve that
failure mode. Another guard loss, 12003 Black, had no move that survived even
on the actual board. Similarly, king-root game 12003 White had no surviving
full-information alternative at the final decision. Final-move safety alone
cannot undo earlier traps.

### King coverage and tactical accuracy are different measurements

For the exact 18,669-board position, 32 independent 256-state samples covered
an average **75.83%** of its 49 possible enemy-king squares under uniform
sampling, versus **100%** with stratification. Nevertheless, mean absolute
error in the vector of immediate-loss fractions was **0.01563** for uniform
sampling and **0.01627** for king stratification. Better king-location coverage
did not improve that tactical estimate.

For the sampled 1,429-board reconstruction, both methods already covered
almost all king locations. Stratification reduced that diagnostic's error from
**0.01546** to **0.01075**. These are two selected diagnostic positions, not
general estimates of playing strength.

### Matched histories isolate retention from changed play

The first retention audit replays eight baseline candidate histories, with
three resampling seeds and both retention methods: **24 reconstructions per
method**, not 48 independent games. It disables wall-clock cutoffs and uses the
same one-million-state cap and 4,096-state retention count. Both methods finish
all 24 histories and include the true board in **1,908 of 1,920** inspected
observations. Both miss it at least once in nine reconstructions. Aggregate
true-board coverage is therefore unchanged on this set.

The expanded audit applies the same comparison to eight additional screening
histories, again with three seeds per method:

| Method | Completed histories | Observations processed | Observations containing true state |
|---|---:|---:|---:|
| Uniform retention | 21/24 | 2,420 | 2,043 |
| King-stratified retention | 21/24 | 2,430 | 2,101 |

There were 2,460 scheduled observations per method. Both had three empty-belief
failures. King stratification retained the true current state on 58 more
observations, but did not reduce the number of depleted histories. Across the
two audits there are **96 reconstructions of 16 recorded histories**, not 96
additional independent matches.

Coverage does not measure posterior calibration; a true current position can
reappear through another compatible trajectory after an earlier sampled
trajectory was lost. Improved coverage alone did not translate into a convincing
win-rate gain in confirmation.

## Research connections and next hypotheses

- **Opponent-aware beliefs.** Obscuro explicitly proposes opponent-model-based
  sampling as future work. Our exact-history failures show why feasible-state
  counts alone are not likelihoods. A next experiment would score hypothetical
  opponent actions using only that opponent's hypothesized private information,
  mixed with broad coverage to avoid prematurely eliminating unusual play.
  This has not been implemented or validated here.
  [Obscuro, §5](https://arxiv.org/html/2506.01242v2#S5)
- **Preserve distinct threats and future observations.** King-square coverage
  improved mechanically without a consistent improvement in immediate-threat
  estimation. A more targeted partition could preserve hidden rook/queen attack
  patterns or distinct possible future observations. Test it first on matched
  histories for depletion and true-board coverage, then in fresh games.
- **Learn values for information states or use several continuation policies.**
  Our leaves use Stockfish values of individual complete boards. Depth-limited
  solving research explains why a single state value can miss strategic
  dependence on an opponent's continuation strategy. Test short continuations
  or values conditioned on private information before investing in a large
  neural model; preserve common actions within each information set.
  [Brown, Sandholm & Amos](https://arxiv.org/html/1805.08195)
- **Measure caution rather than assuming it helps.** Penumbra combines particle
  beliefs with representations of information states and separately investigates
  caution and paranoia. Its mechanisms differ from our one-step guard, and its
  Reconnaissance Blind Chess rules differ from MIT FoW. It is useful inspiration,
  not direct evidence that a conservative override should win here.
  [Clark, DSMCP](https://arxiv.org/pdf/2110.01810)
- **Train against a population.** Black opened `d7d5` in all 40 baseline and
  screening games. That observation motivates the paper-inspired queen probe,
  but one predictable action need not imply an exploitable full strategy.
  If an exploiter succeeds, test its opponent's counter-adaptation and retain a
  mixture of historical opponents. PSRO provides the appropriate population
  framework; this study does not implement PSRO.
  [Lanctot et al.](https://arxiv.org/abs/1711.00832)

## Validation and reproduction

The existing 62 tests pass, including new native structural checks of rare
stratum coverage, inverse-inclusion weights, exclusion predicates, deadlines,
the risk guard, and private-history-preserving opening overrides. Local native
undefined-behavior sanitizer results are recorded with the study. Eight
recorded search decisions with fixed serial work matched the original frozen
executable exactly
on moves, strategies, expansions, iterations, state counts, root counts, gadget
mixing, and Stockfish calls when experimental flags were disabled. This replay
check does not exercise adaptive capacity reduction.

Example screening command, after building native binaries:

```sh
.venv/bin/python benchmarks/reference_match.py \
  --candidate research --opponent research \
  --candidate-root results/frozen-king-v1 \
  --baseline-root results/frozen-2c28db3 \
  --pairs 4 --seed 12001 --seconds .15 --worlds 256 \
  --candidate-arg=--king-retention \
  --output results/new-retention-screen
```

Use new output directories and fresh seeds for additional evaluation. The
recorded configuration and hashes, rather than this example's path names, are
the authoritative provenance.

The [small JSON study](../benchmarks/studies/belief-sampling-2026-10-20.json)
is an index of results. Its
[compressed companion](../benchmarks/studies/belief-sampling-2026-10-20.json.gz) includes
every complete replay, both players' per-move metrics, failed games, forensic
analyses, matched-history audits, fixed-work checks, frozen source snapshots,
build manifests, test logs, and the confirmation plan and load note.
