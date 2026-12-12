# Retiring consumed probability bookkeeping

The memory-growth study preserved all work and performed 2.69 times as many
transitions, yet resolved exactly the same 95 checkpoints. At large decisions,
64% of retained objects were quiescent historical nodes. This separate experiment
changes the representation of consumed work rather than increasing the cap again.

The invariant is that every probability increment is either still pending, part
of an active successor cursor, already accumulated at current endpoints, or
rejected by evidence/rules. A historical node with zero pending and zero active
mass has already distributed its entire incoming contribution. Its transition
probabilities depend only on its exact state, repetition context, event and frozen
model. The stored cumulative incoming total is no longer needed to propagate a
future increment. Therefore we propose to retire that object immediately. A later
arrival recreates it with only the new mass, leaving earlier successor mass intact.

For example, after a node has distributed mass 0.2 among its successors, removing
that node does not remove the successors' 0.2. If another 0.1 arrives later, the
recreated node distributes 0.1, not 0.3. Current endpoint objects, active batches,
pending mass and the private event ledger are retained. No hypothesis is pruned
and no probability is renormalized at retirement. This argument depends on the
model being a function of the encoded state; a recurrent hidden-history policy
would need its policy state in the key as well.

The isolated C++ fork maintains an ordered set of quiescent interior nodes.
An arrival removes a node from that set before adding pending mass. Service
retires at most one object between deadline checks, recycles its slot and removes
its exact-state index entry. Reconstructed nodes regenerate move menus. This can
cost extra CPU and can change equal-priority scheduling ties; memory reduction
alone does not establish a better bot. Frozen kernels and packages are unchanged.

Qualification uses 12 fresh generated/rule fixtures, two priors and seven service
schedules. The new seventh schedule fully propagates an initial 0.25 contribution,
retires all interior objects, then injects the remaining 0.75 through a diagnostic
API. It must reconstruct the retired path and match the independent Python-rule
posterior exactly without counting the first contribution twice. This injection
exists only in the diagnostic library, not a playing entry point.

Every service boundary checks the partial probability envelope; full snapshots
and explicit posterior-distance checks supplement the incremental independent
oracle. Existing pause, observation append, compaction, late-arrival, zero-time,
capacity-denial/resume and corrupted-evidence controls remain. At least one
retirement blocked by the old oldest-layer rule must be observed. Floating
tolerance is 1e-10, not certified interval arithmetic. All 168 comparisons must
pass before a separate fresh authentic-history cost/coverage test. No playing
integration, games, default changes or uploads are automatic.
