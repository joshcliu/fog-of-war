# Final king-survival priority

This opt-in candidate uses the frozen all-game-resolving, system-allocator Misty
that scored 18.5/24. It does not include tree refinement or soft-neighborhood
selection. No default, native binary, evaluator, world capacity, root sampling,
clock formula, or ordinary material guard changes.

After the existing final king guard, a chosen action with at least 5% immediate
king-capture risk in the complete independent sample can be replaced by the
highest-valued legal action with zero such risk. Both actions must be supported
in every sampled world and have finite search values. The threshold is the
existing upstream hard king threshold. This removes the final value-band veto
only for that case. If no zero-risk action exists, nothing changes. The same rule
applies to a completed action retained after deadline interruption, without new
sampling or evaluation. A stale risk table is an error; an incomplete table
cannot redirect a move.

The motivating short-clock loss chose Kxf2 with 5/51 modeled king risk. Kh2 had
zero risk in the sample but a much lower search value. The actual hidden rook was
present among the search roots. The existing material guard may reject an escape
because it loses a rook; that particular internal branch is not yet established
by an instrumented replay. The proposed intervention is defined independently
of that explanation, using the complete final risk table.

The major risk is overdefense: sampled fractions are not calibrated likelihoods,
and zero sampled risk is not guaranteed safety. Giving up material can still
lose. Saved-table changes and teacher-forced histories are mechanism evidence,
never wins, Elo, or proof that an alternative would have saved a game.

The registered preflight tests policy boundaries, default-off identity, retained
actions, unchanged fixed-work search, two-color actual protocol turns, and four
unused private histories. It also records a bounded shared-host startup/turn
responsiveness diagnostic. It does not authorize games or rewrite the stopped
soft-selection cohort's host-admission policy. A new strength protocol and fresh
seeds are required after reviewing its results.
