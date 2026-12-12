# External-sampling solver diagnostic V1

This is a new finite-game architecture experiment after root-only sampling
failed its efficiency gate. No playing engine, default or release is changed.
The hypothesis is that sampling opponent actions within each root will deliver
better equilibrium solutions per second than dense ordinary CFR.

## Algorithm and average strategy

Both arms use alternating ordinary regret matching, without predictive updates,
regret clipping, PUCT, Resolve/Maxmargin or cross-turn reuse. One complete round
updates White then Black. Each pass freezes the profile before committing deltas.
The dense reference enumerates all roots/actions. The candidate samples one root
according to its chance weight and a pure opponent policy, caching one sampled
action per opponent information set per pass. It enumerates the updating player's
actions, including those currently assigned zero probability. Terminal values
are corrected by target root weight / root draw probability. Chance occurs only
at the roots of these finite graphs.

Average strategy is accumulated for the **non-updating** player. Each visited
occurrence adds that player's strategy, with the same root correction. Its
expected contribution is chance weight times that player's own reach times its
strategy; the dense reference accumulates exactly that. The sum of root chance
weights over an information set's occurrences is a fixed positive constant.
Perfect recall makes own reach the same for those occurrences, so the constant
cancels when normalizing the accumulated strategy. This derivation is checked
separately from regret updates; averaging only visited updater strategies would
introduce opponent-reach bias.

This follows the external-sampling direction in
[Lanctot et al., 2009, Section 3](https://www.cs.cmu.edu/~kwaugh/publications/nips09b.pdf).
It does not claim that arbitrary sampling is compatible with our existing
predictive solver or its changing root gadget.

## Mechanics gate before comparisons

Independent terminal-path enumeration must match dense raw regret and average
increments within 1e-9. Exhaustively enumerate all sampled opponent pure policies
and all roots under nonuniform root sampling, and compare expected increments
to that oracle. Cover uniform, deterministic and random profiles; equal and
unequal chance in Kuhn poker; and a hidden-action fixture with the same opponent
information set appearing multiple times within a sampled root. Check exact
node counts and one RNG draw for that shared information set. Reject an invalid
perfect-recall partition. Exact information-set best responses must match
brute-force pure responses on the small games.

Kuhn's analytic equilibrium must give value -1/18 and Nash gap below 1e-12.
One dense and four fresh sampled runs each receive 20,000 full-tree equivalents
of node work. Require every final average policy to have gap <=0.04 and value
within 0.03 of -1/18. A mechanics or convergence failure stops before comparisons.

## Matched private-tree comparisons

Use all eight previously inspected private graphs, with fixed frontier values,
private information sets and uniform root chance. These are development
surrogates, not held-out chess strength or gadget qualification. Validate every
graph's perfect recall and action consistency; none may be silently excluded.
Repeat independent dense raw-update checks on all eight graphs.

Each graph has four paired seeds. For each pair, run both arms from scratch under
two separate budgets: node work at 50 and 200 full-tree equivalents, and measured
solver wall time at 1 and 4 seconds. Alternate dense/sample order across pairs
and graphs; alternate work/time mode order across graphs. Each pair uses the same
pinned lane. A round ends only after both player passes; record actual visits,
rounds, per-player passes, time, checkpoint overshoot, exact final Nash gap, value,
policies and separate audit time. End-of-round overshoot must stay <=0.25 seconds.

The primary usefulness gate uses final equal-time gaps:

- At least six of eight graphs: sampled median gap <=1.10*dense median gap+0.001.
- Median across graphs of the median paired sampled/dense gap ratio <=0.80.
- Every seed: sampled gap <=2*dense paired gap+0.01.
- All mechanics, provenance, resource and time-overshoot checks pass.

The denominator for gap ratios is floored at 1e-9 solely to define zero cases.
Work curves are secondary explanatory evidence, not an alternate path to pass.
No parameter changes, selected seed reruns, dropped graphs or gate relaxation.
Even a pass only supports a native prototype and future gadget/online checks;
no strength games launch automatically.

## Resources and stopping

Sketch5, parent source/compute ownership, eight parallel graph workers; each uses
one disjoint physical core with its SMT siblings, one thread, 1 GiB address-space
limit. Keep 16 GiB memory reserve. No GPU benefits this small Python graph test.
Record placement, CPU availability sample, load, memory and subprocess execution.
The contracts run first, followed by exactly eight graph children. Per-child
timeout 300 seconds. Preserve failures and partial files; never overwrite or
reroll. Hash all source, input graphs and interpreter before/after the run.

Plan: `benchmarks/plans/sketch5-external-sampling-2026-11-12-v1.json`.
Runner: `benchmarks/sampled_solver/external_study.py`.
Output: `results/sketch5-external-sampling-2026-11-12-v1`.
Fresh seeds: contract 88700001; poker 88700011–14; tree i uses
88710001+10*i through 88710004+10*i. Prior root-only results remain unchanged.
