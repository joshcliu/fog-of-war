# Why opponent sighting helped White more than Black

White Sighting RC2 earned 110.5/200 against submitted Fogitos v7. Its White seat used the sighting feature and scored 60.5/100. Ordinary v7 scored 55/100 as White on the same openings. The opening-paired gain was 5.5 percentage points with a 95% interval of −7.5 to +18. Both Black seats used the submitted v7 binary and scored 50/100 and 51/100. All 400 games finished without forfeits. This supports retaining the frozen White candidate for further use. Its 60% full-match qualification target was 120/200. [Match audit](../results/sketch5-v8-white-sighting-rc2-2026-11-24-v1/direct-summary.json) · [Research package](../dist/research/fogitos-v8-white-sighting-rc2.zip)

## What happened when Black actually used the feature

The fresh White result also depends on how the game started. With both players free from move one, RC2 scored 25.5/50 and ordinary White scored 25/50. With a prescribed opening they scored 35/50 and 30/50. The paired 95% intervals on the score-rate changes were −17 to +19 percentage points on natural starts and −9 to +28 on prescribed starts. Nearly all of the observed head-to-head gain came from the latter. [Fresh game ledger](../results/sketch5-v8-white-sighting-rc2-2026-11-24-v1/direct-closed.jsonl)

Two earlier studies compared sighting with ordinary search using the same faster belief updater, opponent, initial clock, opening and seat seeds. All 110 prescribed four-ply starts were distinct. The intervals below resample whole openings, keeping the two colors and both treatments together.

| Seat | Sighting points out of 110 | Faster updater alone | Paired gain in score rate, 95% interval |
|---|---:|---:|---:|
| White | 77.5 | 61.5 | +14.5 pp (+2.7 to +26.4) |
| Black | 40 | 45.5 | −5.0 pp (−15.9 to +6.4) |

The White-minus-Black difference in the effect was 19.5 percentage points (+3.6 to +35.0). White gained and Black lost points in each block separately. One opening includes a frozen v7 startup failure as Black against the sighting arm. Removing that entire opening leaves gains of 15 points for White and −5.5 for Black across the other 109. On the 60-opening block that also had a submitted v7 control, ordinary Black scored 29.5/60, the faster updater alone scored 20.5/60, and adding sighting scored 18.5/60. That block cannot attribute the full Black deficit to the sighting feature. Full-game point comparisons measure all downstream changes once timed searches diverge. [Matched scores and telemetry](../results/local-v7-sighting-by-color-2026-11-24.json) · [Analysis program](../benchmarks/v8_black_defense/sighting_by_color.py)

## Which decisions get the extra search

The difference also appears in on-board finishes. With sighting, White won by king exposure 71 times versus 58 with the updater alone, and lost that way 27 times versus 45. Black won by king exposure 35 times versus 41 and lost that way 65 times versus 60. The remaining outcomes were repetition draws and the one White startup win described above.

The feature compares the current two highest-utility moves when their estimates are close. On up to 12 sampled roots it asks whether the opponent gets a stronger reply after seeing our move. If one candidate already makes the king capturable, the sighting routine skips the pair on that board. The ordinary solver still scores the terminal result. The telemetry records how much additional search went to informative replies. It does not record the individual counterfactual utility of every candidate at commit time. [Sighting search](../benchmarks/v7_sighting_games/search.inc#L43) · [Terminal rule](../results/sketch5-v7-reveal-and-sighting-300-2026-11-24-v1/sources/runtime.hpp#L83)

The feature directed search on 617/4,743 White turns and 628/4,626 Black turns. On 160 Black turns the true board showed an existing attack on the king, and only nine received directed expansions. Before ply 24, Black faced such attacks on 19/1,100 decisions and White on 8/1,083. These are replay measurements after the decisions. One last telemetry row per color was unavailable in the sighting arm; the match scores include both outcomes. The evidence supports a mismatch between which replies attract extra search and the defensive decisions Black faced on these fixtures. It leaves open how much of the strength difference that mismatch causes. [Turn counts](../results/local-v7-sighting-by-color-2026-11-24.json)

## Could Black actually see a defense?

Black can also benefit from posing a harder problem for White. On shared opening 4237240048 three directed expansions preceded the first divergence. Black played `5…c5` and won, while the faster-updater control played `5…Be7` and lost. On opening 4237240014 White chose `e4` and won where the control chose `c4` and lost. These are illustrative timed games. Reaching the same position before the first different move does not isolate that move's eventual point value. [First-difference audit](../results/local-v7-sighting-games-review-2026-11-24.json)

Of 65 Black king-capture losses, 13 had a logged final search decision, no prior overflow and at most 128 compatible boards. We replayed every one, supplying only Black's private diagrams and its recorded own moves to the historical updater. The board count matched at every Black turn in all 13 games. For each final move and legal alternative we counted boards on which White could immediately take the king. Counts give each compatible board one vote. The live search can assign different reach weights. This audit measures one-reply survival, and selection on terminal losses prevents extrapolation to all games. [Per-position results](../results/local-v7-sighting-terminal-risk-2026-11-24.json) · [Reconstruction program](../benchmarks/v8_black_defense/terminal_risk.py)

- In five of the 13 there was an alternative that survived on every compatible board. In a sixth, an alternative reduced exposure from 19/58 boards to 4/58. In the other seven, the played move tied for the lowest immediate risk. Two of those seven were already lost on every board for every move. None of the 13 received any sighting-directed expansions on the final decision. Both qualifying White losses had a universally safe alternative, so this weakness can affect either color.
- In game 4261400057 Black played `54…Ke4` with 212 seconds and 69 boards. On 25 boards White could take the king immediately. The actual attacker was a pawn on f3. Four moves (`Kc3`, `Kc4`, `Kc5`, `Kd3`) survived on all 69. The original search completed 827 iterations, gave `Ke4` probability one and recorded eight sighting comparisons with zero directed expansions. A separate replay of the new defense probe found the risk and still kept `Ke4`. Its short continuation valued `Kd3` at −0.727 versus −0.622 for `Ke4`. Whether a safer square earns a game point requires a continuation. [Compatible-board audit](../results/local-v7-sighting-risk-v7-4261400057-score-black.json) · [Defense probe evaluation](../results/local-v8-black-defense-pawn-recheck-2026-11-24.json)
- In game 4261400060, `58…Qc1` lost the king on one of 17 boards. On that board a hidden White queen had moved to f5. Both `g6` and `Kh8` would have saved it in the actual position, but either exposed it on four of the 17 boards. No move survived on all 17. An omniscient replay would make these defenses look better than the evidence available to Black did. [Compatible-board audit](../results/local-v7-sighting-black-queen-example-2026-11-24.json)

## What did choosing the defense buy in fresh games?

Sketch5 finished all 64 registered v7 origins on 32 lanes. In 20, the probe endorsed switching Black's move and both continuations played to the end from identical histories, search trees and clocks. Black earned 5/20 with the defense and 6/20 with its original move. Three losses became wins and one became a draw. Four wins became losses and one became a draw. The other eleven outcomes stayed the same. The paired difference was −5 percentage points (95% interval −32.5 to +22.5), with zero forfeits. The study missed its qualification gate. In the separate development position, both the original queen capture and the knight block eventually lost. [Prospective protocol](../benchmarks/plans/sketch5-v8-black-cover-forks-2026-11-24-v2.json) · [Sketch5 result](../results/sketch5-v8-black-cover-forks-2026-11-24-v2/result.json)

The referee replay audit showed that the original move kept the king safe for the immediate reply on the real board in all 20 switches. Both branches could still lose later. The median flagged risk was 4.3% of sampled private boards. The experiment measured the cost of guarding against a plausible threat, and encountered zero actual immediate captures among those 20. It therefore supplies no conversion estimate for a position like the 25/69 pawn case. The most informative follow-up would include quiet defenses vetoed by the short evaluation, stratify by private-board risk before play, and see whether the original move and best defense earn different terminal points within each stratum. [Independent replay audit](../results/local-v8-black-forks-review-2026-11-24.json)

## Reproducing the historical audit

With the two archived game directories fetched, run these commands from the repository root. The second analysis rebuilds the original belief from private inputs and checks each turn's board count before reporting risk.

```sh
.venv/bin/python -m benchmarks.v8_black_defense.sighting_by_color
c++ -std=c++17 -O3 -DNDEBUG -fPIC -shared results/sketch5-v7-reveal-and-sighting-300-2026-11-24-v1/sources/belief.cpp -o /tmp/fow-historical-sighting-belief.so
.venv/bin/python -m benchmarks.v8_black_defense.terminal_risk /tmp/fow-historical-sighting-belief.so
```
