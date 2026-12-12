# Fresh-root knowledge inspection — November 6

This is a structural diagnostic, not a new playing candidate. The live Linux
guard-shortcut and Mac information-cost screens remain unchanged.

Obscuro's [ConstructSubgame algorithm, Figure 9](https://arxiv.org/html/2506.01242v2#S0.F9)
places each newly sampled state in a singleton opponent information set. It
therefore gives the modeled opponent the starting-state distinction for these
new roots. This is an approximation for search, not a claim that the actual
opponent sees the board. Retained parts of the old tree can still model the
opponent's imperfect information.

Our native `EqEngine.add_root_from_fen` begins both players' observation histories
at zero, supplemented by the previously repaired own-castling history. Children
extend those histories with private observations. The Resolve gadget separately
assigns a follow/exit choice to each sampled world. Its per-world choices do not
by themselves establish how later opponent decisions are partitioned.

**The source difference is not yet an actionable bug.** Valid current roots have
the same own pieces and private observation. Their differing enemy pieces are
visible to the modeled opponent, so its next observation may already distinguish
all relevant roots. The tree also retains subsequent observation histories; it
does not forget everything at every node. Adding a root tag without finding an
actual merge could spend effort without changing a useful decision.

The registered diagnostic checks six existing private-support contexts, both
colors, with a stable prefix of at most 128 roots per context. It expands the
unchanged native tree to depth three or 32,768 nodes, whichever bounds the work.
It checks actions and transitions against the referee, then compares native
information sets with explicit private memory and, separately, opponent root
identity. It records concrete witness paths and coverage rather than searching
for a favorable game score. No Stockfish evaluation, CFR solve, action selection,
new game or candidate patch occurs.

Nine detector/EP controls and all input/transition checks must pass. A valid merge
would justify a separate witness and value-impact review. No merge would argue
against implementing this change on the current evidence. Neither result
qualifies a bot for strength testing. Failures are preserved without replacing
cases. The job must wait for the existing local compute lock.

V1 failed during argument-parser initialization, before acquiring compute or
performing a diagnostic: its filename `inspect.py` shadowed Python's standard
library module. The failed dispatch, source and protocol are preserved. V2 moves
the diagnostic into a directory without that filename and uses fresh seeds.
Before it acquired compute, source review found a second diagnostic issue:
native XFEN omits unusable en-passant targets while raw FEN retains them. V2 was
withdrawn before any diagnostic case ran. Its dispatch and withdrawal are saved.

V3 compares semantic en-passant rights and adds three controls: unusable targets
must compare equal, available captures must remain distinct, and captures legal
in fog despite an orthodox pin must retain their rights. The other six detector
controls, case selection and bounds are unchanged. V3 has fresh diagnostic seeds
and waits behind the existing local compute lock; no results are available yet.

Current protocol: `benchmarks/plans/macos-root-knowledge-inspection-2026-11-06-v3.json`.
Runner: `benchmarks/misty_root_knowledge_probe/study_v3.py`.
The two strength studies are unaffected.

## Completed V3 diagnostic

All nine controls and all six private-context cases passed. Across 260 checked
root boards and 196,513 native nodes, the probe found **zero merges of differing
explicit private memories and zero merges of differing opponent root states**.
All cases reached the declared node cap, so this is bounded negative evidence,
not proof about every tree or depth. It does not justify a root-identity patch.

The completed gate is
`results/macos-root-knowledge-inspection-2026-11-06-v3/gate.json`. No new game,
policy decision, default change or strength claim resulted from this diagnostic.
