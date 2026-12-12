# Decision-directed world discovery

The failed continual-search screen and subsequent exploration diagnostic motivate
a change to how the search constructs its game. Some selected actions were fatal
in compatible worlds that none of the 32 random roots represented. More work
inside those roots cannot reveal an omitted root state. Conversely, our earlier
static threat-stratified sampler scored only 8.5/24; improving a risk estimate is
not by itself evidence of stronger play.

This prototype first searches, then challenges the proposed action against a
larger private belief, adds a bounded number of missing worlds, and searches
again. Unlike a final-move guard, the added worlds participate in all subsequent
core and root-gadget updates. No move is overridden. This is a first, restricted
oracle for immediate king-capture replies, not a complete adversarial oracle or
a novel theoretical convergence guarantee.

Obscuro's [construction algorithm, Figure 9](https://arxiv.org/html/2506.01242v2#S0.F9)
replenishes roots from the compatible set and assigns new states singleton
opponent information sets. Here the new difference is action-conditioned
discovery within a turn. We retain our tested fresh-optimizer fork when changing
the search game, retaining structure and leaf evaluations without carrying stale
regrets. The current prototype accepts cold informed-root subgames only. It does
not yet repair continual history-count crowding or assert paper parity.

## Locked diagnostic

Use the same eight historical private contexts as the exploration study, with
fresh seeds, at most 32 initial random roots and a 32,768-node cap. These contexts
have already informed development; they are not held-out strength evidence.
All three arms independently reconstruct the same complete, nontruncated private
belief and perform 256 identical initial iterations. They then perform a second
512-iteration solve after a fresh optimizer fork:

- **Unchanged support:** retain the first tree and its original roots.
- **Random additions:** add up to eight uniformly sampled roots from a uniformly
  probed pool of at most 4,096 previously unrepresented worlds.
- **Directed additions:** prioritize immediate king-capture counterexamples to
  the initial proposed move, round-robin across attacker-square/type signatures;
  fill any remaining slots uniformly from that same pool.

Both addition arms have exactly the same root count. Both use the same probe and
pay the scan in the diagnostic, even though random addition need not scan in a
production implementation. Initial tree fingerprints must match in all arms.
All retained history nodes remain distinct. Every new root has the same own
information set, a distinct informed-opponent identity, and completely evaluated
legal actions before publication. A failed refinement retains the prior tree.

New roots use the same cold-root alternate value and uniform group prior as the
old ones; there is no danger bonus, importance-weight correction, or probability
claim. Up to eight of forty groups are intentionally threat-selected. The learned
Resolve/Maxmargin root weights can concentrate further on them. This is a biased,
robust support expansion and may over-defend. Full-belief danger fractions are
uniform compatible-set diagnostics, not opponent probabilities or game utility.

Eight parallel Sketch5 lanes each receive two physical cores/four logical CPUs,
with source/compute ownership, per-worker memory limits, serialized Stockfish
startup, and unchanged frozen native engine/Stockfish. No GPU work is useful for
this CPU tree diagnostic. Preparation gets 30 seconds and each phase has a
120-second watchdog; these are deliberately diagnostic limits, not 180+2 playing
budgets. Equal iterations and equal final root counts for the addition pair do
not guarantee equal CPU work. Record wall times, nodes and all failures.

## Gates and stopping rule

Native fixtures must preserve inactive parity, same private information,
distinct opponent identities, old-tree immutability, retained structure, bounded
weights and the previous tree across a deadline. Every private case must pass
input/hash checks, exact-belief reconstruction, initial fingerprint equality,
legal complete policies, all 768 iterations, no evaluator restart/hard kill,
and structural-transfer audits.

The applicability gate requires at least one formerly absent threat represented,
one changed move versus random addition, one reduced full-belief danger count,
positive summed per-context compatible-fraction reduction, and no newly dangerous
directed move where random addition was safe. This only qualifies a mechanism
for separate held-out and ordinary-clock evaluation. It does not select a bot.

One attempt per registered context/seed; stop admissions and drain on an error.
Do not replace failed contexts, tune on these outcomes, or launch games
automatically. A negative result is retained. Numerical exit-value handling must
still be qualified before another continual full-game study. The frozen v5
checkpoint, previous failed studies, defaults and arena submission are unchanged.

Protocol: `benchmarks/plans/sketch5-continual-discovery-2026-11-12-v1.json`.
Runner: `benchmarks/continual_search/discovery_study.py`.
