# All-game resolving screen — November 2, 2026

The complete fresh screen scored **18.5/24 (18 wins, 1 draw, 5 losses)** against
the frozen Linux Adaptive incumbent. The paired 95% bootstrap interval was
62.5–89.6%. All 24 games and eight safety games passed the independent audit of
results, exact commands, private inputs, both clocks and provenance. There were
no forfeits. Safety scored 6/8. The worker exited successfully before final fetch.

This passes the historical screening threshold, but misses the user's separate
20/24 objective. No confirmation, replication or default promotion has occurred.
The candidate remains experimental. The earlier allocator screen's 11/24 used
different seeds; the difference is not a controlled head-to-head effect estimate.

## What changed

Only Misty v1.6's resolving phase limit changed from the first 14 plies to the
whole game. The System allocator runtime, 32 roots, 8,192-node tree ceiling,
262,144-world belief cap, five-second adaptive maximum and evaluation stayed
frozen. The prior diagnostic verified actual post-opening resolving calls.

## Games and failure modes

Black scored 12/12; White scored 6.5/12. This split motivates checking opening
robustness, but is a small sample rather than evidence of a universal color effect.
All five losses ended on searched decisions with no zero-risk legal action in
the independent belief sample. Two temporary emergencies occurred earlier in
1402110 White and 1402111 White, each with unfinished enumeration and pending
input worlds. Search resumed afterward; the bot did not remain on fallback.

- **1402108 White, ply 6:** after `e4 d5 exd5 Qxd5 d4 Qa5`, it chose `Be3`.
  All eight compatible boards were available, including the true queen on a5.
  Every action had nonzero immediate king risk; Be3 had risk 1/8. This was a
  decision under uncertainty, not an omitted-world or deadline failure.
- **1402110 White, ply 110:** only the king remained. The chosen Kh3 had sampled
  risk 348/1000 and value about −0.925. A lower-risk move existed, but this does
  not establish that the game could be saved. Its earlier emergency was at ply 50.
- **1402107 White, ply 52:** one compatible board remained and every legal action
  lost the king immediately. Analysis should look earlier than the final move.
- **1402103 White:** a threefold repetition ended a position the evaluator rated
  highly. Repetition awareness is a possible later, separately tested hypothesis.
- **1402102 White, win:** a rook invasion and queen recapture narrowed the belief
  from 6,035 to 97 boards; the final selected action had zero sampled king risk.
- **1402101 Black, win:** queen/rook coordination continued as the belief narrowed
  from 150 to 10 boards. Final selected actions had zero sampled risk.

Private observations, selected actions and sampled risks were inspected before
using full-board replay truth to explain outcomes. No counterfactual escape was
counted as a win. All ending records are in the completion review; four detailed
private examples are preserved in a separate immutable completed-game snapshot.

## Next controlled change

Freeze this candidate as the experimental parent and test whether the tree-size
limit should stop growth while allowing further equilibrium iterations. Of 843
searched decisions, 359 returned at least half a second before their allowance;
all their final snapshots had at least 6,942 nodes (median 7,754). The logs do not
record exact stopping causes, so the next diagnostic must reproduce and trace
actual capacity exceptions before claiming this mechanism is present.

The patch cannot add depth or recover missing belief support, and extra iterations
could reinforce an inaccurate evaluation. It therefore needs separate mechanism,
clock, safety and fresh-game validation. No other policy changes are bundled.

Evidence: `results/sketch5-misty-resolve-throughout-games-2026-11-02-v1/` contains
`completion-audit.json`, `completion-review.json`, stage summaries and replays.
Protocol: `benchmarks/plans/sketch5-misty-tree-refinement-diagnostic-2026-11-02-v1.json`.
