# Continual-search exploration findings — November 12, 2026

The complete full-game architecture screen failed: 13.5/24 versus matched cold
search, including one numerical crash, and 5.5/24 versus frozen Fogitos v5.
The subsequent exploration diagnostic qualifies a mechanical correction but does
not establish playing strength. Defaults, checkpoints and arena submission are
unchanged. No research job is currently running.

## Completed diagnostic

Eight authentic private-history contexts, two fresh-evaluator arms each, identical
exact reconstructed beliefs, sampled roots and search seeds, 512 iterations per
arm, 32-root target and 32,768-node cap. Four contexts were selected losses; four
were historical controls. Runs were concurrent on eight disjoint two-core/SMT
lanes with serialized evaluator initialization. All 16 solves completed; no
search deadline, evaluator restart/hard kill or integrity failure. These cold
fixed-work probes do not recreate the original timed continual searches.

The frozen scheduler chose root `i % N` and exploring player `i % 2`. At even N,
each root received only one exploring player. The opt-in schedule swaps each
root's exploring role on successive full sweeps. It restored both-role coverage
in all five even-root contexts; the three odd-root contexts were unchanged.
Default-off native-tree and policy parity passed. Only one of eight final moves
changed, between two immediately king-safe alternatives. Immediate king-danger
counts did not improve. This is not a reason to run another strength screen yet.

All inspected exposed-king frontier values were correct. The existing profile
already enables king-aware leaves. Some such positions are expanded rather than
marked native terminal, but this test found no incorrect exposed frontier scores.

## The actionable support gap

| Private context | Full compatible set | Dangerous worlds for chosen move | Dangerous sampled roots | Both arms chose |
|---|---:|---:|---:|---|
| v5-03 White, ply 30 | 10,352 | 134 | 0/32 | Nc3-b5 |
| v5-09 White, ply 38 | 316 | 5 | 0/32 | Ke1xe2 |

These are counts within a compatible set, not calibrated probabilities of the
opponent's actual play. They demonstrate missing tactical support in these fresh
samples. They do not prove what was in the original game's unlogged root sample.
Both moves also match the historical losing moves. More exploration cannot find
a hidden configuration omitted from every root.

Conversely, the 24-world v5-08 White context searched all 24 worlds and chose Rh2
safely in both cold probes, whereas the historical continual search chose Bxg4
and lost. Different sampled/retained histories, iteration counts and carried
boundary values remain possible explanations; there is no clean causal ablation
for that original decision yet.

## Next architectural question

Investigate **decision-directed root discovery**: after an initial policy is
available, inspect the larger private belief for configurations that contradict
its tactical assumptions, admit a bounded number of those worlds into the search,
and resolve the expanded game. Preserve completed policies and charge discovery,
root initialization and re-solving to the same turn budget. This changes what
the search knows, rather than vetoing a move after the search has finished.

Before implementing a playing variant, measure two things in a separate declared
diagnostic: (1) whether existing retained history occurrences crowd out new
physical worlds (`len(current)` currently controls replenishment), and (2) whether
counterexample admission changes choices without dominating the model with rare
worlds. Distinct private histories must not be merged merely because their boards
match. Deliberate robust support enrichment is not unbiased posterior sampling;
its chance/gadget weights must be specified and checked explicitly. The failed
static threat-stratified sampler remains relevant negative evidence.

Use fresh seeds, genuine private-history inputs and separate development/validation
contexts. Record root support, admitted witnesses, model weights, regret reset,
clock cost and actions before any new normal-clock games. No new test is authorized
by an unregistered draft alone; the next protocol must be saved before execution.

The old exit-value crash remains a separate correctness item. A strict rejection
at 1.0000000000000002 was reproduced, showing a plausible roundoff path, but the
actual offending value was not logged. Future code must record it and distinguish
small roundoff from real out-of-range values before a continual game is launched.

## Evidence

- Protocol: `benchmarks/plans/sketch5-continual-exploration-2026-11-12-v1.json`.
- Job: `sketch5-continual-exploration-2026-11-12-v1`, completed in about 89 seconds.
- Review: `results/continual-exploration-review-2026-11-12-v1.json`.
- Audit verified 186 local input pins, 309 unchanged remote hashes, all 16 policies,
  private action sets and sampled-root danger calculations. Full-belief counts
  come from the twice-reconstructed qualified native enumerator; reviewer did not
  run an independent second full-history enumeration.
- Full-game review: `results/continual-fullgame-review-2026-11-11-v3.json`.
