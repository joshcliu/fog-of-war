# Opponent memory and opening search depth

Does an opening search improve if its simulated opponent remembers plausible sightings? When several possible boards give us the same decision, can we safely spend less time on the deeper lines they share? This study tests both changes against submitted Fogitos v7. Each policy plays the same 50 opening and seed blocks as White and Black at 180+2. Twenty-five blocks start from the initial position and 25 use fresh four-ply prefixes. [Sealed protocol](../benchmarks/plans/sketch5-v8-opening-memory-decay-2026-11-26-v1.json)

| Policy | Opponent history on fresh roots | Active search depth |
| --- | --- | --- |
| Control | Eight-move census default | Eight-move census default |
| Memory | Compatible predecessor history if available | Default |
| Decay | Default | Reduce repeated deeper work in positions that agree |
| Combined | Compatible predecessor history if available | Reduce repeated deeper work in positions that agree |

All four start with the uncapped eight-own-move census, ordinary post-choice reply preparation, and a 256-root search target thereafter. The separate before-commit intervention has its own fork study. Full Linux games, clock and process failures, and paired terminal scores determine eligibility for replication.

## What changes

The memory pool starts from the known opening. It carries up to 256 legal trajectories. Each turn it applies our actual move and enumerates enemy moves that produce the two views we received. Within each parent it gives legal enemy moves a uniform prior. On overflow it resamples in proportion to surviving trajectory mass. A new root draws one opponent memory conditional on its exact endpoint. That memory includes the simulated opponent’s own moves and observations. Native search can share an opponent strategy across paths with the same history, including counterfactual moves of ours. Unmatched boards retain the original synthetic identity. Regrouping opponent information sets can also change the solver’s group weights. Both are effects of the tested change. The memory pool does not change board eligibility in the main belief. [Implementation](../benchmarks/v8_opening_architecture/memory.inc)

The depth experiment examines active decisions and simulated next decisions through own turn 12. It keeps branches active for choices with close scores, disagreement with the current shared policy, or a costly explored opponent reply. Among positions sharing our private history, leading move and value band, it retains an increasing number of deep examples as the group grows. For other already-expanded continuations it stores their current backed-up value and skips deeper solver work. All moves and tree nodes stay in memory. Every suspended subtree wakes before the next turn’s harvest. This can save solver time, and it can also temporarily hide an important line that the initial evaluation undervalued. The game results test the balance. [Implementation](../benchmarks/v8_opening_architecture/decay.inc)

## Evidence and interpretation

The native contract checks two distinct boards with identical opposing observations, conditioning on the correct endpoint, a dangerous reply, value preservation when a subtree goes dormant and restoration of its children. Private development replays and a frozen-settings comparison run separately on Mac. Linux repeats qualification before game admission. [Native contract](../benchmarks/v8_opening_architecture/contract.cpp) · [Local qualification](../results/local-opening-memory-decay-2026-11-26-v1/checks.json)

The primary comparisons are each treatment’s change in game points against v7 relative to the common control. Both seats stay together in the paired uncertainty calculation. We also report the interaction, both colors, time, forfeits and fallback use. For diagnosis we record how often a root actually inherits a memory, how accurately the search forecasts the next played enemy move, and how many solver passes actually skip a suspended continuation. A candidate needs at least 60/100, observed use, zero forfeits in itself and the control, and a positive multiplicity-adjusted lower bound over control before fresh replication. [Runner](../benchmarks/v8_opening_architecture/study.py) · [Queue receipt](../results/local-dispatch/sketch5-v8-opening-memory-decay-2026-11-26-v1/state.json)
