# Private castling history plus corrected regret

The isolated candidate retains the validated counterfactual-reach correction
and adds only the acting player's own castling rights to its private search
history. Each player's root history starts with that player's own rights;
subsequent observations roll that same private field into the history. Thus
rights that were known earlier remain remembered after both branches lose them.
No hidden opponent rights or hidden opponent pieces enter the acting player's
key. The old constructor defaults this option off, and the Python experimental
route enables it only with `FOW_EQ_CF_REACH=1`. Tree/infoset carryover is rejected
for this experiment. The original sources and installed native module remain
untouched.

The [preflight protocol](../benchmarks/plans/macos-misty-private-castling-2026-11-04-v1.json)
freezes 29 sequential local processes: an offline native build, fourteen
partition controls (including hidden-information controls and remembered past
rights), independent regret and Kuhn checks, default-off parity, private-turn
cost checks and four fresh reconstructions of the failed private endpoint.
Every reconstructed query must retain its exact 98-world support and complete
without a partition inconsistency. All previous failed safety games remain
counted and preserved; the original failed random tree is not rerun.

The arithmetic and timing thresholds are unchanged from the reach preflight.
Kuhn's returned-policy NashConv must be at most 0.02, its diagnostic average
at most 0.01; corresponding value errors use those same thresholds. Both
default-off controller fingerprints and all native old-method statistics must
match the frozen runtime. Corrected native calls must finish within 100 ms,
and whole turns within the unchanged budget plus 100 ms.

There are no games in this protocol. A passing result only admits separately
registered fresh safety games at the established 30+1 and normal 180+2 clocks.
The earlier 15+0.1 mandatory-guard failure is still unresolved. No timing,
larger-tree, belief, evaluator, guard or repetition change is combined, and no
Linux source upload may occur while the live timing cohort owns the server.
