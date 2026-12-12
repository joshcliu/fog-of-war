# A loss with a nonempty belief and completed search

Source: `results/sketch5-bootstrap-complete-games-2026-11-18-v1/memory/safety-frozen-131819402-black/game/`.
This closed 30+0.5 safety game ended after 88 plies. It is diagnostic evidence,
not a normal-clock strength result. Referee positions below were inspected only
after the game; no candidate inputs were changed.

At ply 87, Memory Growth RC3 had 6,219 current compatible boards, sampled 128
search roots, completed 95 solver passes and returned a checked search decision.
All 128 roots had received their initial evaluator batch; no material-only root
initialization, empty-belief fallback, process failure or clock forfeit explains
this particular loss.

The selected move was `b5a4`. In the actual position it moved the pawn shielding
Black's king on b4 from a white rook on b6. That rook was hidden in Black's
private observation. The independent guard's 1,000-world sample counted an
immediate king loss in 54 worlds for `b5a4`, versus 49 for `d4d3`. Every legal
action had some sampled king risk, so the existing zero-risk-alternative guard
did not intervene. Search values were about -0.779 and -0.806 respectively:
the searched preference was deliberate under its sampled objective, not an
alphabetical emergency move. These counts are empirical sample frequencies,
not calibrated probabilities of the actual opponent.

There is also a publication interaction worth profiling. The commit trace's
later optional path favored `d4d3`, but did not finish every required check;
publication restored the prior fully checked `b5a4` decision. The move used
0.730 seconds of a 0.749-second budget. Keeping an incompletely checked action
would defeat the interruption contract; the appropriate investigation is how
much final-check work is repeated and whether that work can finish earlier.
The timing-budget design is in `v5-publication-budget-design-2026-11-18.md`.

Black was already roughly 730 centipawns down in literal material before this
move. The actual rook did not immediately capture the king after `d4d3`, but
that does not establish that the alternative saves the game. A claim about
improved play needs private-history continuations and fresh matched games.
This example separates three questions: how representative the worlds are,
how risk is priced by search, and whether optional final decisions finish in
time. Increasing the tree memory ceiling alone answers none of those questions.
