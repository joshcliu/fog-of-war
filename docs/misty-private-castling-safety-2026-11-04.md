# Corrected regret and private castling: safety passed

The isolated Mac candidate passed all eight preregistered safety games: four
30+1 games and four 180+2 games, each capped at 80 plies. The independent
replay audit also passed, reconstructing legal moves, both private views,
clocks and terminal outcomes and checking source/native identities and exact
commands. Six corrupted identity/routing copies were rejected. No game was
replaced or replayed.

The candidate had zero emergency decisions, zero forfeits and no solver errors.
The unchanged parent had ten emergency decisions. The slowest measured
corrected native pass was 1.52 ms, below the registered 100 ms limit. Normal-clock
games exercised both at least 1,000 king-guard worlds and at least 4,000 tree
nodes. All searched decisions satisfied the existing mandatory king-guard audit.

The capped results were four wins and four draws (6/8 points). **These are safety
results, not a strength screen.** Their move cap and different private histories
prevent treating the score or emergency-count difference as proof of stronger
search or better belief maintenance.

In the first normal-clock game, the parent reached unfinished-empty output at
ply 47 and completed-empty output at plies 49 and 51. At ply 51 its private
observation showed a white knight on b5 attacking its king on c7; the alphabetical
emergency move `a6a5` ignored that threat. This repeats the already documented
emergency-policy weakness. No alternative was simulated, and the result cannot
be attributed solely to the corrected solver. The existing emergency-policy
experiments remain separate; none is added to this candidate.

Evidence:

- [Safety gate and eight recorded games](../results/macos-misty-private-castling-wire-2026-11-04-v1/gate.json)
- [Independent replay and identity audit](../results/macos-misty-private-castling-wire-review-2026-11-04-v1/gate.json)
- [First normal-game private analysis](../results/misty-time-partial-review-2026-11-04/first-castling-normal-game-review.json)
- [Native and private-history preflight](misty-private-castling-results-2026-11-04.md)

The separately preregistered
[24-game Mac screen](../benchmarks/plans/macos-misty-private-castling-screen-2026-11-04-v1.json)
has launched against frozen Idle Budget. It uses fresh seeds 2323101–2323112,
both colors, sequential 180+2 games with the ordinary 1,000-ply cap. The tested
binary and flags are unchanged. Advance only after all 24 games, at least 15
points and zero failures with clean audits; any failure stops for review.

Timing remains the original five-second adaptive allowance. Belief capacity,
root count, tree cap, Stockfish depth, guards and emergency behavior are held
fixed. No Linux upload, default change or automatic confirmation is authorized
by these Mac results. The independent Linux timing cohort continues on its
original frozen Idle Budget base, with no solver correction mixed in.
