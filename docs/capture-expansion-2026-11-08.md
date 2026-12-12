# Opponent-capture search allocation

The closed Linux material-reply review found that the actual damaging reply was
represented in saved search roots in 49 of 74 persistent material-loss events.
More retained boards alone would not address those cases. The earlier opponent
prediction decomposition also localized its gains to captures, while worsening
quiet-move prediction. Neither observation proves that a capture-biased search
will play better; they motivate this isolated test.

The opt-in candidate uses the frozen combined-correctness, fog-EP, Idle Budget
and catastrophe-shortcut parent. During our-perspective leaf expansion, an
opponent node normally samples the modeled current strategy. When a nonterminal
capture child is available inside the existing KLUSS set, the candidate instead
chooses uniformly among those capture children with probability 0.25. The other
0.75 follows the existing sampling route. All other selection paths, regrets,
utilities, beliefs, roots, guards and clocks remain unchanged. Immediate king
captures already have exact terminal utilities and need no further expansion.

This is a new allocation heuristic, not an opponent posterior or a claim of
faithful reproduction of the [Obscuro expansion rule](https://arxiv.org/html/2506.01242v2).
Every capture is identified inside an already available hypothetical search
board. The decision never receives the referee's actual hidden board.

## Registered diagnostic

- Protocol: `benchmarks/plans/sketch5-capture-expansion-2026-11-08-v1.json`.
- Runner: `benchmarks/misty_capture_expansion/study.py`.
- Output: `results/sketch5-capture-expansion-2026-11-08-v1`.
- Separate Linux build; two pinned physical cores/four threads, no GPU, existing
  source and compute locks, 8 GiB address-space ceiling and 6 GiB RSS gate.
- Native exact-RNG and official-rule capture controls, default-off parity, and
  the existing counterfactual-reach, seed-initialization and castling contracts.
- Third game numerically for each color against each of the five opponents in
  the closed Linux cohort. Select the first eligible searched turn at or after
  plies 20 and 50, without outcome filtering or replacement of missing cases.
- Fixed 64-iteration parent/candidate comparisons on saved private root subsets,
  fresh matched seeds, unchanged five-second ceiling. First two also compare
  the rebuilt feature-off candidate with the frozen parent.
- Require all correctness/integrity checks, at least 12 cases, four activations,
  two changed root policies and one changed final move. This establishes only
  applicability; all cases remain in the report, including negative changes.

A pass permits separately registered full-history safety and strength games.
A failure does not permit trace replacements or a relaxed gate. No games,
default changes or uploads are automatic. At registration the implementation is
prepared, but no build or diagnostic has run.

The earlier proposed Linux risk-increase census was already completed in
`results/coverage-followup-2026-11-07/linux-risk-pipeline-census.json`: 18 of 5,830
decisions retained an increase, none from zero to positive sampled risk, and one
was a terminal loss. That evidence did not support making this the next broad
repair; the census was not duplicated.

The registered V1 job was dispatched once on Sketch5 on November 8 (worker PID 811430). Upload verified 155 pinned inputs. Startup/readiness checks precede the isolated build; no pass or game result is claimed yet.

## Completed result

The worker completed at 20:16:18 UTC with exit code zero. All 46 processes,
including the build, native contracts and every selected private context,
completed cleanly. Closed inspection checked all 396 pinned source/input files,
the protocol identity, exact native default-off results and both complete
controller default-off fingerprints. No recorded evaluator or clock failure
occurred. Native artifact identities were verified remotely before and after
each subprocess; this is not a separate local binary execution.

| Measure | Result |
| --- | ---: |
| Predetermined eligible contexts | 19 |
| Contexts with forced capture exploration | 17 |
| Changed root policy probabilities | 15 |
| Changed highest-probability action | 0 |
| Changed final action | 0 |

The mechanism works, but the required final-action gate failed. No safety or
strength games follow. In these contexts, it was not a later guard cancelling
a different highest-probability choice: the maximum stayed unchanged. The result
does not show that full-budget play would always be identical; the registered
64-iteration diagnostic nevertheless failed, and was not extended or rerolled.

Extra mixture RNG draws can change subsequent paths even in a context where no
capture draw occurs. Thus changed policy probabilities alone do not demonstrate
better tactical reasoning. The comparison kept the actual parent and candidate
seeds matched, and every context remains included.

Evidence: `gate.json`, `comparisons.json`, `native-gate.json` and
`closed-inspection.json` in the registered output directory.

## Next distinct question

Source inspection confirms the current controller forces `max_actions=1`: it
purifies the solved strategy to a single action. The paper/source already offer
a separate limited-support mixed extraction path. A future isolated diagnostic
can test whether retaining a small solved mixture changes decisions without
changing search, beliefs or budgets. This would start from the frozen parent,
not combine with this rejected capture-expansion feature. It needs explicit
support/stability rules, random-stream isolation, unchanged-search fingerprints,
and a private-risk audit before any games. No such experiment is registered or
launched by this report, and more randomization is not assumed to be stronger.
