# Persistent information-cost primitive: verified, not installed in a bot

The [registered local native diagnostic](../benchmarks/plans/macos-misty-information-cost-native-2026-11-05-v1.json)
passed. This is a prerequisite for a later controller experiment, not a strength
result. It ran no Stockfish queries or new games, changed no default and did not
upload sources to Sketch5. The live Linux correctness cohort is unchanged.

## What changed

The [isolated builder](../benchmarks/misty_information_cost/build.py) starts from
frozen Mac Misty source and includes the previously tested seed-once,
counterfactual-reach and private-castling corrections. Its new native API can
assign a cost to each root action before any root information set is initialized.
All ordinary calls retain zero-cost behavior; there is no playing-controller
flag or automatic activation yet.

Each descendant stores the cost paid at its root action. Raw evaluator scores
are reduced by that cost when seeded. Newly expanded terminal nodes include the
same cost in their terminal payoff, so deeper search cannot erase it. A repeated
leaf evaluation replaces the raw estimate and pays the original cost once;
it does not accumulate another charge. Smart initialization, regret updates,
PUCT statistics and resolving value readers all see the adjusted payoff.

The perspective player receives `raw utility - cost`; its opponent receives
the negative of that quantity. This defines an auxiliary zero-sum search
objective. Terminal win/loss values can consequently extend outside the original
[-1, 1] range. They are not relabeled actual game rewards. Inactive native calls
retain their original behavior exactly.

The motivation is the root-action information penalty described in
[Zhang's thesis, Section 3.8.1](https://csd.cmu.edu/sites/default/files/phd-thesis/CMU-CS-25-121.pdf#page=75).
The separate [passive diagnostic](information-acquisition-source-review-2026-11-05.md)
measured its observation partitions with the original coefficient. This native
test deliberately uses small prescribed costs to verify arithmetic and state
semantics; it does not tune the coefficient or reproduce the complete agent.

## Evidence

All seven child processes completed under the local compute lock, nice priority,
6 GiB process-tree memory limit, offline build and 1,800-second overall budget.
The build took about 18 seconds. Source and artifact identities are in the
[candidate manifest](../results/macos-misty-information-cost-native-2026-11-05-v1/candidate-manifest.json);
the runner checked 105 input hashes before and after each child.

The [gate](../results/macos-misty-information-cost-native-2026-11-05-v1/gate.json)
records:

- Exact native default-off parity against the frozen Mac module.
- Passing seed-preservation and 36 counterfactual-regret oracle scenarios after
  changing the leaf-seeding implementation.
- Four two-world terminal cases, covering both perspectives and zero/nonzero
  costs. All native statistics, PUCT and resolving value outputs matched an
  independently constructed tree with explicitly transformed payoffs over eight
  passes each. Repeated seeding did not double-charge costs.
- Ten chess growth fixtures, covering both colors, castling, en passant,
  promotion and king capture: 988 total nodes, with three further expansion
  layers along bounded branches. Independent terminal-history calculations
  matched eight regret passes per case; maximum error was approximately 1.1e-16.
- Sixteen invalid or nonfresh assignments rejected without mutation, including
  duplicate roots, aliased children, changed perspective, nonfinite costs and
  attempts after seeding or traversal. Separate fixtures verified that smart
  initialization uses net payoff while subsequent evaluation preserves policy.

These checks establish the tested primitive's behavior. They do not establish
full-turn parity, interrupt safety, memory overhead at a full tree, private-history
activation frequency, Linux performance or better play.

## Required next integration boundary

A separate controller protocol must batch the already-required root expansions,
collect every root's private observation partition, assign all costs before the
first root is seeded, then evaluate each expansion exactly once. It must use a
published current endpoint with complete, never-truncated support; an unfinished
or retained count cannot stand in for the paper's exact belief size.

The penalty must remain inside the existing total turn deadline. Default-off and
ineligible turns need exact fixed-work parity. Interrupted root collection must
not publish a partially priced policy. Tree/infoset carryover stays excluded.

Resolving also needs an explicit objective convention: changing followed-subgame
utilities while leaving its outside-option values unchanged changes that
optimization. The present tests verify consistent native value reads, not the
full gadget's safety guarantee. Likewise, future blueprint export must distinguish
physical continuation values from an already-paid current-turn cost; a future
turn must not accidentally charge it again. Those controller and blueprint
boundaries remain unimplemented and require tests before any game experiment.

Fresh private-history tests and separately registered safety games must precede
a strength screen. No candidate was selected or promoted by this diagnostic.
