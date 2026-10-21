# Research plan

Question: under the same computation budget, can better beliefs and allocation
of search improve an Obscuro-inspired Fog of War agent?

## Milestones

1. **Working harness (implemented):** official referee and observation-only legal moves,
   paired games, reproducible seeds, submission packaging, saved example games,
   plus an in-process simulator and controlled hidden-threat scenarios.
2. **Belief tracking (first bounded prototype):** update possible hidden boards from our entire observation
   history and own moves. Reject hypotheses inconsistent with visible pieces,
   empty squares, visibility masks, captures and move timing. Keep truth from
   replays exclusively on the evaluator side. The current particle approximation
   can lose support permanently; improving recovery and rare-threat coverage is
   the next inference problem. See the first [experiment](experiment-2026-10-20.md).
3. **Paper reference (independent reconstruction implemented):** `reference/` now
   implements the search pipeline separately from the old one-step heuristic.
   See the [fidelity audit](obscuro-fidelity.md): shared information sets, PCFR+,
   unfrozen subgame carryover and pinned Stockfish are tested, while throughput,
   repetition history and some reconstruction conventions limit equivalence to
   the authors' implementation. Benchmark and profile this reference before
   interpreting extensions as improvements over Obscuro. In particular, full
   enumeration currently causes clock losses and needs a faster implementation.
4. **Opponent modeling (hand-designed priors implemented):** weight plausible enemy actions using observed history.
   Compare uniform weighting, simple chess priors and learned models. Include
   unfamiliar opponents to measure overfitting.
5. **Adaptive allocation:** spend more search on uncertain or dangerous decisions;
   measure whether it helps under the same total time. Retain coverage of rare
   king threats and test the tradeoff against pessimistic play.
6. **Learned evaluation (stretch):** train policy/value components with self-play;
   compare against the search baseline and heuristic leaf evaluation.

## Evaluation

Use both colors, matched seeds, fixed time limits and held-out opponents. Report
win/draw/loss with uncertainty, king-exposure losses, invalid moves, timeouts,
initialization time, per-move compute and belief-set size. Ablate one component
at a time. A few attractive replays are motivation, not evidence of strength.
Training data may contain full-state labels, but runtime policies receive only
their own observation histories. Hold out complete games/opponents to avoid leakage.

## Reading

- [Obscuro, Zhang and Sandholm](https://arxiv.org/abs/2506.01242): hidden-state
  enumeration, knowledge-limited subgame solving and incremental search. Our
  primary reference; no author code has been integrated. The independent
  reconstruction uses the official course rules. Public third-party ports were
  audited and not adopted unchanged; see the fidelity audit.
- [ESCHER](https://www.mit.edu/~gfarina/2023/escher_iclr23/): variance reduction
  for regret minimization in large imperfect-information games.
- [Information Set Monte Carlo Tree Search](https://eprints.whiterose.ac.uk/id/eprint/75048/1/CowlingPowleyWhitehouse2012.pdf):
  information-set search and pitfalls of naive determinization.
- [Reconnaissance Blind Chess tournament](https://proceedings.mlr.press/v220/gardner23a/gardner23a.pdf):
  practical hidden-state tracking and opponent models. Its separate sensing
  action differs from this course's Fog of War rules.

Implement and understand the belief/search baseline before attempting all extensions.

## Current round: search and learned evaluation

The native baseline and earlier studies are complete; none of the earlier
challengers established a repeatable strength improvement. The active
[search and value study](search-and-value-study-2026-10-20.md) runs three tracks:
root breadth versus depth, latent-threat expansion priorities, and a small
learned leaf evaluator. All heavy work shares one compute lock. The local
coordinator at `results/research-round-2026-10-20/coordinator.json` records live
runners and the next steps for the approved 30-minute research follow-up.

Wait for all eligible screens before selecting one challenger. Require fresh
confirmation, replication, and opponent-style checks before replacing Adaptive.
Prediction improvements alone do not establish stronger play.
