# Decision-directed discovery: clock and value qualification

This separate study qualifies a deployable decision schedule and explains the
previous prototype's decisions. It neither retunes nor rescores the completed
eight-context discovery experiment. No full games launch automatically.

## Exact postmortems

Three deterministic postmortems use the frozen private inputs, root sets,
selected additions and seeds of cases 0, 1 and 3 from the prior diagnostic. The
only change is publication telemetry. Initial/final policies and final value
must exactly reproduce the saved outputs. These are explicit debugging
reproductions, not rerolls or additional successes in an experiment's sample.
They cannot satisfy a new efficacy gate and do not amend any previous score.

Record each opponent group prior, alternate value, follow probability, Maxmargin
probability and effective entry weight, together with each root's action values.
For a selected move that exposes the king, record whether the opponent reply
node was expanded, its king-capture probability, regrets and child values.
This separates omitted worlds, unlearned replies and the resolving objective.

Telemetry belongs to the last **published complete policy**, even if subsequent
work ends at a deadline. Weighted action values and the reported policy value
must reconstruct from the saved roots/weights. An exact parity fixture checks
that recording values does not change native state or policy.

## New clocked contexts

Choose both candidate colors from v3 frozen-v5 screen game indices 4, 5, 10 and
12, without outcome filtering. For each, use the first candidate decision at or
after ply 40, or the last candidate decision if the game ended earlier. These
eight contexts were not used by the discovery development probes. Freeze their
actual private observations and own moves, with fresh seeds and alternating
random/directed arm order. Do not replace a difficult/unavailable case.

Reconstruct the previous private endpoint off-clock. Then charge the final own
move/opponent transition, belief processing, root sampling, search, discovery,
refinement and telemetry to the original clock's ordinary allowance:
`min(available, 5, 0.8*increment + max(0, clock-10)/50)`. Use the existing 0.15s
maximum publication reserve and at most 1s ordinary belief update, with the
existing empty-belief idle recovery allowance.

The first search gets 35% of the remaining turn time. Discovery gets 20% of what
remains after that search and scans a uniform sample of at most 4,096 worlds.
Unlike the prior all-or-nothing scan, it retains every completely checked
position when the phase expires. Random and directed arms share this schedule;
each adds at most eight worlds, then uses the remaining original turn budget to
refine. If new-root preparation expires, publish the first complete policy.
Never reuse a policy from a previous turn. These choices are locked, not a sweep.

Both arms start a cold subgame each turn but retain analyzed structure within the
turn. Cross-turn history replenishment and the old carried-boundary exit-value
crash are outside this candidate. No claim of a repaired continual bot is made.
The values/weights use the same cold informed-root convention; the directed
selection is still deliberately biased and may over-defend.

## Gates

Run exact telemetry parity, weighted-value consistency, deterministic partial
probe interruption and prior-policy preservation contracts. All three
postmortems must reproduce exactly. All 16 fresh decision arms must have legal
complete policies, current private roots, zero evaluator restart/hard kill,
finite reconstructible values, and elapsed time no more than the allowance plus
0.15s. Require at least 12 refined decisions and one with added worlds; otherwise
the architecture is not sufficiently usable under this schedule. No danger-score
or win threshold is applied to these contexts.

Use up to eight disjoint Sketch5 lanes under parent source/compute ownership,
four logical CPUs and a 6 GiB RSS gate per lane, serialized ordinary 13s evaluator
startup, 30s prior-history preparation and 900s child watchdogs. No GPU workload.
Preserve every failure; stop admissions and drain on integrity/infrastructure
errors. A pass only permits separately registered safety and balanced strength
games. No new defaults, arena uploads or confirmation follow automatically.

Protocol: `benchmarks/plans/sketch5-discovery-clock-2026-11-12-v1.json`.
