# Decision-directed world discovery: full-game screen

Registered before games. This is the first full-game test of the new discovery
controller. It does not resume either failed continual-search screen.

The architectural hypothesis is that search can choose its own missing worlds:
form a policy on 32 random compatible roots, inspect up to 4,096 other compatible
worlds for immediate king-capture replies to the proposed move, add up to eight
witnesses, and refine the retained tree. Both phases use the existing mixed
Resolve/Maxmargin solver. Optimizer state resets after support changes; analyzed
nodes and leaves remain. This deliberately changes the search distribution and
is not posterior inference or a guaranteed safe policy.

The development diagnostic improved two decisions in eight historical contexts.
Only one improvement introduced a previously absent threat; the second also
reweighted already represented danger. A third loss was a modeled risk tradeoff:
all five dangerous roots correctly predicted the king capture. None of these
observations establish playing strength.

The V2 clock qualification passed all 16 decisions on eight lanes, including six
augmentations. It verified 225 local and 348 remote pins. Prior history was
prepared off-clock, so full on-policy games remain essential. V1's two setup
failures and excess worker allocation remain failed evidence.

## Candidate and one explicit capacity repair

Use the qualified cold-per-turn discovery controller and native build, with
unchanged 35% initial-search / 20% remaining-probe schedule, 5-second maximum
whole-turn allowance, 262,144 belief cap, 32 initial roots, eight additions,
32,768 tree nodes, depth-one leaves, top-one current-policy commitment and no
final-action guard. The clock is 180+2. All belief and search work is charged.

Code inspection found that a full initial tree can leave insufficient capacity
for new roots. A versioned precheck now refuses the entire augmentation before
copying or changing the tree. The controller publishes its completed initial
policy in this case, as it already does for a preparation deadline. This is the
only candidate change after clock qualification. Before games, remote tests
must demonstrate exact successful-path native/RNG parity, atomic refusal with
unchanged tree, and an actual controller decision preserving its initial policy
after an injected capacity refusal. Do not swallow arbitrary exceptions.

There is no cross-turn tree reuse, no repair claim for the old continual
exit-value crash, no trained network and no new fallback heuristic. If the main
belief is empty, the prototype's existing private-legal emergency move remains;
log and score it, without excluding that game.

## Comparisons and resources

- Eight full safety games: two balanced pairs against each comparator.
- Then 24 balanced-color games against identical search with random additions.
  Both arms pay the same discovery scan; only selection of added worlds differs.
- Another 24 balanced-color games against the frozen Linux Fogitos v5 package.
  This measures whole-bot strength, not an isolated ablation.
- Fresh paired 88401xxx/88402xxx safety, 88411xxx random-screen, 88412xxx v5-screen seeds;
  opponent seeds are paired candidate seeds plus 1,000,000.
- Up to 16 simultaneous games, each on two physical cores/four hardware threads.
  One parent source/compute lock; separate outputs and inactive-bot suspension.
  At most two simultaneous bot constructors, preserving normal 13/15-second
  initialization limits. Six-GiB process-tree RSS gate, 16-GiB host reserve,
  3,000 seconds per game and four hours total. No GPU: this implementation has
  no useful GPU work. Shared-server speed is not arena-equivalence evidence.

Safety is an integrity gate, not score selection. Record every result before
auditing. The passive auditor reconstructs official moves, private observations,
clocks, terminal outcomes, published policies, sampled-root observations and
weighted action values. Its synthetic preflight must reject nine independent
corruptions. Resource, protocol, provenance, forfeit or clock failure stops new
admissions and drains already running games. Preserve all failures and unplayed
seeds; no silent reroll. The 1,000-ply guard is censoring, not a natural draw.

Complete both screens before selecting. Advance only with at least 15/24 points
in each, zero forfeits on either side and clean audits. No automatic confirmation,
default change or upload. A successful screen still needs fresh confirmation,
replication and opponent diversity. Inspect meaningful losses and representative
wins in seed order, separating empty belief, omitted threats, represented but
underweighted threats, inadequate continuation values, and clock effects.
