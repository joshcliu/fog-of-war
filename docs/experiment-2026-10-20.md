# First research experiment: belief-conditioned king safety

## Frozen before held-out runs

Date: October 20, 2026. Development seeds: 1–3 and 10–13. Held-out seeds:
1001–1020, each in both colors. No policy or parameter tuning on held-out results.
Default candidate: 256-particle cap, capture/mobility opponent prior, 150-point
penalty for sampled immediate king-loss probability. One root action is scored
across all retained hypotheses. This is not an Obscuro reproduction or CFR solver.

The initial 48-particle pilot won 5/6 against the capture baseline, but spent
53% of its moves with depleted beliefs. Against the visible-only heuristic it
won 7/8, with 64% depleted moves. Increasing the cap to 256 on the same 8 pilot
games produced 8/8 and reduced depletion to 26%, at a maximum observed 0.191s
per move. These are development results, not held-out evidence.

Before freezing, a correctness fix also made post-move observations eliminate
hypotheses where our king would already have lost. A regression test covers the
distinction between surviving our move and responding to a new enemy threat.

## Comparisons

40 games per comparison (20 seed pairs), standard initial board, official rules,
180+2 simulated clocks, 1000-ply cap:

1. Original random policy vs capture baseline.
2. New belief policy vs capture baseline.
3. Visible-only heuristic vs capture baseline.
4. Belief policy vs visible-only heuristic.
5. Uniform opponent prior vs capture baseline.
6. Zero particle king-risk penalty vs capture baseline (other scoring unchanged).
7. Belief policy vs original random policy.

Use the unmodified MIT referee for rules/visibility/terminal results. The
in-process simulator passes only a side's observation to each agent. Account
for observation processing plus move selection on each side's own clock.
Separately verify subprocess protocol and packaged-agent execution.

Record W/D/L, score, normal king-exposure losses, runtime/protocol faults,
per-move wall time and fraction of moves with depleted beliefs. Bootstrap whole
seed pairs, not individual correlated color games, for descriptive score
intervals. Omit degenerate intervals. These multiple comparisons are exploratory;
there is no confirmatory significance claim or implied arena Elo.

## Synthetic diagnostics

Four hidden-attacker templates (queen, rook, bishop, knight), both colors and
horizontal symmetries, 20 tie-breaking seeds: 320 decisions per policy. Each
decision provides a two-state prior and an identical visible observation across
those states. The evaluator checks whether the chosen move is safe in both.
These diagnostics intentionally supply belief support and therefore test action
selection, not state inference. Symmetries and tie seeds are not independent
trials. Do not interpret their safety fraction as a full-game win rate.

## Limitations to keep visible

- A finite particle set can lose the true history. Depletion triggers explicit
  visible-board/last-seen-threat fallback, never fabricated consistent particles.
- Surviving particles can also exclude the true state without detectable depletion.
- No calibrated probability, equilibrium, or safety guarantee is claimed.
- Opponent priors are hand-designed, not learned opponent models.
- Both players' information sets and higher-order beliefs are not solved.
- This does not yet implement adaptive search or learned evaluation.
- Local timing is not a Linux arena CPU/memory benchmark. Opponents are weak
  baselines; success here does not establish competition strength.

## Held-out results

All 280 planned games completed with **zero illegal-move or time forfeits**.
Every loss below was a normal king-exposure loss. There were no draws.
The policies and parameters were not changed after starting these runs.

| Candidate | Opponent | W / D / L | Score | Descriptive paired 95% interval | Moves with depleted beliefs |
| --- | --- | --- | --- | --- | --- |
| Original random | Capture | 2 / 0 / 38 | 5% | 0–12.5% | N/A |
| Belief | Capture | 38 / 0 / 2 | 95% | 87.5–100% | 18.0% |
| Visible only | Capture | 30 / 0 / 10 | 75% | 60–87.5% | N/A |
| Belief | Visible only | 37 / 0 / 3 | 92.5% | 85–100% | 20.4% |
| Uniform prior | Capture | 38 / 0 / 2 | 95% | 87.5–100% | 12.7% |
| Zero particle king-risk weight | Capture | 36 / 0 / 4 | 90% | 80–97.5% | 18.5% |
| Belief | Original random | 40 / 0 / 0 | 100% | Omitted: degenerate bootstrap | 6.6% |

Against capture, the belief candidate averaged 40ms per move including observation
processing, with a 192ms 95th percentile. Across the full study its slowest move
was 446ms. These are local macOS measurements, not arena performance guarantees.
The visible-only heuristic averaged 0.20ms against capture; this study compares
whole policies, not equal-compute alternatives.

The controlled diagnostics produced 320/320 decisions safe across both supplied
hypotheses for belief scoring, 99/320 for visible-only scoring and 138/320 for
random play. These deliberately difficult hidden-attacker positions reveal a
failure mode; they are not an estimate of ordinary position frequency. The
belief policy was given the correct two-state support in these diagnostics.

### Interpretation

The new policy is substantially stronger against these weak local baselines.
Direct play against visible-only scoring supports the value of the combined
belief and fallback system. It does not isolate inference from the additional
fallback heuristics, and does not establish performance against serious bots.

There is **no evidence here that the capture-biased opponent prior helps**:
uniform weighting achieved the same result with less depletion. The explicit
particle king-risk penalty improved the observed result by only two games; this
small comparison does not establish a reliable causal benefit. Removing that
penalty retains visible-board safety and fallback penalties, so it is not an
ablation of all safety reasoning.

The main unresolved problem is losing plausible histories. Once the set empties,
the current bot uses heuristics for the remainder of the game. Even nonempty
sets may omit the true state; this study did not measure that hidden failure.

### Next experiment

Test whether preserving rare king-threat hypotheses during resampling, combined
with recovery from earlier belief checkpoints, beats ordinary resampling under
the same compute budget. Recovered hypotheses must satisfy the observation
history; do not create convenient full boards that only match the current view.
Measure true-state coverage on the evaluator side, depletion, risk calibration,
clock usage and win rate. Use new seeds and stronger, unfamiliar opponents.

This is a concrete research hypothesis inspired by Obscuro's hidden-state
reasoning, not a claim of novelty or an implementation of its subgame solver.
The frozen candidate remains unchanged for comparison with the next version.

## Reproduce and inspect

```sh
make check
make scenarios
.venv/bin/python benchmarks/run_study.py
```

The study runner refuses to overwrite existing experiment directories. Run in a
fresh checkout or preserve and move old local results before rerunning. Outcome
summaries, source hashes and all 280 game outcomes are tracked in
[`benchmarks/studies/2026-10-20.json`](../benchmarks/studies/2026-10-20.json).
Its commit field records the pre-implementation base; the source hashes identify
the exact candidate evaluated. Full replay frames and move diagnostics remain
in ignored local `results/heldout-*` directories.

The team remains inactive at 1500 with zero rated games. No research candidate
was uploaded or activated. The arena's
[submission page](https://www.mit.edu/~6.7980/fow/?tab=submit) states that rated
games count toward team Elo across all versions; validation games are unrated.
