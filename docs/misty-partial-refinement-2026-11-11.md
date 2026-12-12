# Partial-pruning feasibility: correct algebra, insufficient measured opportunity

The registered local diagnostic completed all nine processes and passed its
independent evidence review. Its usefulness gate **failed**: none of eight
private-history trees reached the required 25% reduction in counted node visits;
four were required. The median reduction was 6.40%. No native pruning backend,
bot integration, games or default change follows this version.

This revisits [Misty issue 6](https://github.com/brianhliou/misty/issues/6) and its
author's correction, already recorded in our November 9 issue audit.
[Obscuro Appendix C.6](https://arxiv.org/html/2506.01242v2#A3.SS6) points to partial
pruning. The relevant rule skips a player's updates when the opponent gives a
history zero reach; it does not discard every action assigned zero probability
by the player being updated. [Brown and Sandholm, 2015](https://www.cs.cmu.edu/~sandholm/www/regret-basedPruning.nips15.withAppendix.pdf)
distinguish this from regret-based pruning with scheduled revisitation.

Our current native pass also maintains unweighted value/visit moments. Those
feed both expansion and final root-action values. Therefore a blind branch skip
would change more than CFR. The bounded hypothesis was to use partial pruning
only after expansion becomes permanently frozen, while separately reconstructing
every root-information-set value moment. Non-root expansion statistics were
explicitly outside the equivalence claim; a future playing backend would have
to prohibit expansion after the switch.

The diagnostic used two player-specific traversals with the same frozen policy,
preserved own-zero-probability deviations, and counted extra work needed for
unweighted root values, including zero-weight gadget roots. It left the actual
bot and native module unchanged. After each real controller decision, a passive
tree snapshot supplied the calculation. A single additional native oracle pass
ran offline after the decision, never inside move selection.

| Private context | Tree nodes | Counted visit reduction |
| --- | ---: | ---: |
| 2404101 White | 5,242 | 9.86% |
| 2404101 Black | 4,567 | 5.58% |
| 2404102 White | 5,526 | 22.33% |
| 2404102 Black | 6,026 | −1.91% |
| 2404103 White | 3,900 | 18.36% |
| 2404103 Black | 5,852 | 7.21% |
| 2404104 White | 4,560 | 4.10% |
| 2404104 Black | 4,995 | 5.13% |

All eight unchanged searches completed 128 iterations. The 36 analytic fixtures
over six passes plus four repeated-root/all-zero-weight cases matched the
independent terminal-history regret oracle and the native update. The eight real
trees also matched native regrets and root moments, with recorded maximum native
discrepancy zero. The separate passive review independently enumerated terminal
histories and reconstructed the work counts.

These counts are **not speed measurements**: they omit branch checks, delta
initialization and caching overhead. The two-player traversal duplicates some
work already shared by the existing merged pass, and root values still require
coverage. This explains why many zero-reach paths do not automatically imply a
large saving. It does not rule out a different merged pruning implementation,
deeper trees, or the paper's much larger search architecture. This protocol
does not authorize retuning its threshold or substituting favorable contexts.

The eight contexts are reused development histories with fresh search seeds
83010001 onward. Belief preparation was bounded but outside the move timer.
Mac results are separate from the unchanged Linux strength cohort.

Evidence:

- [Protocol](../benchmarks/plans/local-misty-partial-refinement-2026-11-11-v1.json), SHA256 `f175df7dc1b3ddc993d554f0e721a3b1bec7d8768614ee7c671fa648ecf82e31`.
- [Raw gate](../results/local-misty-partial-refinement-2026-11-11-v1/gate.json).
- [Independent review](../results/misty-partial-refinement-terminal-review-2026-11-11.json).
- [Calculation](../benchmarks/misty_partial_refinement/analysis.py) and [reviewer](../benchmarks/misty_partial_refinement/review.py).
