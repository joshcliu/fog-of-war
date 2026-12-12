# Fogitos v11-RC15 capture review

**Completed December 1.** The prospective test finished all 80 starts against v10 with zero forfeits. RC15 completed 211 capture reviews. At the first changed move in each of six games, the alternative improved one outcome, worsened one, and matched four. Both lines scored 42/80 with 33 wins, 18 draws and 29 losses apiece. The seed-paired 95% interval on the score difference was −3.75 to +3.75 percentage points. The test required eight changed games and a net gain of four points to advance. The screen and field confirmation stayed closed. [Fork decision](../../../results/arena-route/rc15-capture-review-20261201-v1/fork-decision.json)

RC15 is a playable experimental Linux package built from castling-fixed RC12c with its ordinary clock. In 200 earlier games against v10, RC12 settings encountered a hidden recapture that still cost at least two pawns after its next move in 30 games. An opponent can also decline a recapture. The prospective experiment measures whether changing the move actually earns points.

After the usual search selects a higher-valued piece capturing a lower-valued piece, RC15 can inspect up to two moves close in search value. It checks how often an unseen defender can take the moving piece and how much material our best immediate retake recovers. It discounts a move only for exchange risk underrepresented among the searched roots. It uses each player's own view for decisions, charges the review to the move clock, and retains the ordinary choice when the check is incomplete.

## Package and evidence

- [Linux ZIP](../../../dist/fogitos-v11-rc15-capture-review.zip) and [SHA-256](../../../dist/fogitos-v11-rc15-capture-review.zip.sha256)
- [Build receipt](../../../results/arena-route/rc15-capture-review-20261201-v1/built.json), [fixed-work parity](../../../results/arena-route/rc15-capture-review-20261201-v1/parity.json), and [extracted ZIP launch checks](../../../results/arena-route/rc15-capture-review-20261201-v1/qualified.json)
- [Short-clock safety results](../../../results/arena-route/rc15-capture-review-20261201-v1/safety/decision.json). At 45+1 against v10, RC15 scored 1.5/4 and RC12c scored 2/4. All eight games completed cleanly.
- [Prospective fork and full-match protocol](protocol.json). The White and Black fixtures reproduced the same moves from identical snapshots. Across 80 fresh starts against v10, the first proposed move change is played both ways from identical clocks and private histories. At least eight forks, four net points and an increase in outright wins unlock a 24-game-per-arm screen. The larger matched v10, v9 and v8 comparisons are conditional on that screen.

From the arena-route checkout, read the current Sketch5 stage with the authenticated session.

```sh
python3 benchmarks/arena_route/tools/remote.py 'cat /mnt/md0/jcliu/fow-arena-route/runs/rc15-capture-review-20261201-v1/progress.json'
```

## Separate repetition experiment

The [detector](repetition-plan.json) looked for a quiet move already played from the same private view while privately counting at least a pawn ahead. On the fixed 200-game v9/v8 archive it flagged 27 games. The referee confirmed a material lead in 26. Only six ended in threefold repetition within the next 12 plies, below the 30% gate. The flagged side scored 18.5/27 with ordinary play. The detector is shelved. [Per-game audit](../../../results/arena-route/rc15-capture-review-20261201-v1/repetition-audit.json)
