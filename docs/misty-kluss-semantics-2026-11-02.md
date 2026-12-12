# Knowledge distance and search depth: a source-review lead

The source finding was reproduced by the registered diagnostic on November 3.
It is not a tested candidate or strength result. The user-shortened confirmation
and failed B/R/S/RS diagnostic remain preserved. Evidence comes from the pinned
upstream archive and predefined synthetic fixtures, not tuned game positions.

Obscuro defines knowledge distance through information-set connections and keeps
the descendants of the selected set. Its order-2 KLUSS construction operates on
that descendant closure. This is distinct from spending one unit of knowledge
distance each time the game advances one move. The paper also allocates solving
time after tree growth stops. See [Sections B.2, C.6 and 3.4](https://arxiv.org/html/2506.01242v2).

In Misty's pinned `src/fow_chess/cfr/kluss.py`, parent/child edges explicitly cost
one graph hop. The native implementation agrees: `kluss_incremental_update`
uses parent distance plus one (`fow_rust/src/lib.rs:4025`), and
`set_kluss_keep_from` retains distances at most `k+1` (line 3059). `select_leaf`
rejects leaves outside the keep set and filters child choices through it
(lines 2979–2998). The soft-selection intervention retries without that filter
when the restricted walk returns no leaf.

A concrete reasoning example: take one retained root and a chain with distinct
observation histories at each depth. Misty's graph assigns depths 0,1,2,3,4 those
same distances. At k=2, the depth-four leaf fails the <=3 check, although it is a
descendant of the retained root. Expanding a depth-three node can still evaluate
its children, so this does not mean Stockfish itself is limited to depth three.
The registered native fixture has now reproduced this code-derived mismatch.

This supports a more specific interpretation of S: it can bypass an artificial
expansion boundary, rather than merely exploring a different interesting line.
R alone can spend longer solving the existing shallow tree. Neither consequence
establishes that the resulting moves are better. Extra depth may still amplify
leaf-evaluation errors or consume the clock.

Do not infer that a singleton current belief makes future Fog of War play fully
observable. Future hidden moves can create uncertainty again. Nor should a
replacement simply give all bidirectional tree edges zero cost: traversing up
and down can admit unrelated branches. A faithful construction needs the selected
frontier/root knowledge set followed by its forward descendant closure.

Before proposing a replacement, use a separately registered tiny-tree diagnostic:
one-root long chain, distinguishable multiple roots, and roots connected through
one player's information. Compare the paper's set construction with the pinned
native mask and soft fallback. Check the actual retained-root scope: if every
search root is already in our current infoset, forward closure includes all
their descendants; a depth mask is then doing a different job. An unrestricted
expansion ablation in that restricted representation would not by itself be a
complete reproduction of the paper's off-infoset subgame construction.

The diagnostic ran once on November 3 after the complete idle-belief-budget
cohort released its source and compute locks. Protocol:
`benchmarks/plans/sketch5-misty-knowledge-scope-2026-11-02-v1.json`; runner:
`benchmarks/misty_knowledge_scope/diagnostic.py`. The frozen Python/Rust runtime
completed with exit 0 in under one second, within the 60-second limit. There was
no build, Stockfish process, bot change or strength game.

Four predefined abstract fixtures check a long chain, disconnected roots, an
internal-source fork, and an information-set bridge. An independent set oracle
uses distance strictly below the requested order, followed by forward closure.
The bridge checks order 2 and order 3 separately; it does not equate Misty's
`k+1` cutoff with the paper's 2-KLUSS definition. A native fixture expands six
predefined starting-board moves with siblings, compares incremental/full masks,
and queries the same deep leaf with and without the filter. It also checks the
native API's same-mover root infoset identity. These are synthetic semantic
fixtures, not sampled beliefs or measured chess strength. The passing result supports the suspected mismatch only; a separately
registered intervention and fresh validation are still needed.

The production source path was reviewed again while confirmation was running.
In the pinned profile, v1.2 disables both `structural_carry` and
`carryover_subtree`, and v1.6 inherits those settings. The all-game-resolving
configuration changes only `gadget_opening_plies`. Thus the fresh-root branch in
`gt_cfr.py` (line 1762 in the pinned archive) is relevant to this candidate;
it constructs roots using `add_root_from_fen`, whose native implementation puts
same-mover roots into the same empty-history infoset. This strengthens the
scope interpretation of the planned native fixture. It is a source-level check,
not execution of the fixture or evidence of improvement. The profile's old
carryover-performance comments describe upstream experiments, not our results.

Source excerpts and hashes are archived in
`results/misty-kluss-semantics-review-2026-11-02`. The failed search diagnostic
also showed that different arms sampled different roots on identical private
histories. A future search comparison must control that input explicitly.


## Follow-up source review, November 3

The current Resolve profile's deterministic top-action extraction is consistent
with the paper's C.8 choice for Resolve. Repeated opening losses alone do not
justify enabling mixing. In pinned Misty, the auto-regime helper uses the gap
between the two highest action values; with its zero threshold that nonnegative
gap selects mixing whenever two finite values exist. It is not a test of the
subgame safety margin. This path is inactive in the frozen candidate.

The semantic verification below is now complete. A controlled descendant-search
comparison is the next question. A future mixing experiment would still need
an explicit criterion and its own validation. See the [paper and source review](../results/misty-v1-opponents-review-2026-11-03/resolve-purification-source-review.json).


## Executed result, November 3 at 12:42 UTC

All four abstract fixtures and the frozen native fixture passed. The native tree
had 157 nodes; path depths one through three remained selectable under the mask,
while depths four through six did not. The depth-six node 128 was rejected under
the mask and returned when the mask was cleared. Incremental and rebuilt masks
matched at each expansion, and the same-mover roots shared an infoset as expected.

The independent artifact audit verified the predefined cases, seed, plan and
source hashes, resource profile, terminal exit status and recorded outputs.
It did not rerun the diagnostic or modify the candidate. The conclusion is
specific to set membership and leaf selection, not full KLUSS safety or a claim
that the paper's entire agent has been reproduced.

- [Native and graph evidence](../results/sketch5-misty-knowledge-scope-2026-11-02-v1/gate.json)
- [Independent completion review](../results/misty-v1-opponents-review-2026-11-03/knowledge-scope-completion-review.json)

A clean next comparison can retain forward descendants of the sampled current
roots while preserving the existing time and node limits. The current profile
has no subtree carryover, and every sampled root belongs to the current infoset.
This makes an unrestricted descendant-selection ablation meaningful within that
representation. It does not add missing off-infoset roots or reproduce the full
paper construction. Fixed root samples and RNG at solver entry are required to
avoid the confounding observed in the earlier search diagnostic.

The minimal implementation path is the existing typed `V2Profile.kluss_k`
setting (`engine_profile.py:74`): pass `None` instead of 2, preserving every
other profile field. `gt_cfr.py:2002` then skips keep-mask installation, while
native `reset_tree` and `reset_tree_keep_infosets` clear the mask before the new
solve (`lib.rs:2640,2668`). This source review supports a profile-only opt-in
ablation without rebuilding Rust. It has not been implemented or validated;
a new protocol must pin the candidate to the completed idle-budget parent and
verify the unchanged input/resource contract before games.
