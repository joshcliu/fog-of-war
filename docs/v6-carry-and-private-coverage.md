# How much search Fogitos v6 carries

Submitted v6 walks the previous search tree to the current ply and collects nonterminal paths. Paths consistent with our actual private history identify the opponent histories to retain. The new tree also keeps paths consistent with those opponent histories, including some outside our actual history. The engine counts matching paths, including repeated board positions, when it decides whether to sample fresh boards. Its replenishment target is the smaller of 256 and the current belief size. There is no separate numerical cap on the number of qualifying paths it keeps. The available time and the tree built on the previous move bound the work in practice. [Root selection in the submitted source](../results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources/search.hpp#L278)

The following counts use only the frozen opponent's seat in the 100 completed normal-clock games in the covered-solve study. Each row includes every logged, searched decision with at least 256 current compatible boards. “Matching” is `carriedWorlds - offPathWorlds`. Different paths can reach the same board. Each game contributes as many turns as it lasted. [Game records with per-seat traces](../results/sketch5-v6-covered-solve-2026-11-21-v1/match)

| Own turn | Decisions | Decisions with zero fresh roots | Median matching paths | Maximum matching paths |
|---|---:|---:|---:|---:|
| 1–10 | 398 | 253 | 473 | 4,056 |
| 11–25 | 932 | 406 | 145.5 | 5,356 |
| 26–50 | 911 | 581 | 637 | 17,005 |
| 51 onward | 152 | 131 | 1,751.5 | 12,982 |
| All | 2,393 | 1,371 | 400 | 17,005 |

In the earlier 200-game study against the Misty-based checkpoint, carrying the tree scored 38.5/50 with a target of 32 and 40.5/50 with a target of 256. Discarding the tree scored 24/50 and 23.5/50 respectively. The paired interval for raising the target with carry on spanned −11 to +18 percentage points. A separate diagnostic filled shortages of distinct boards on 41/99 positions and uncovered zero previously absent immediate threats on the referee board. [Carry factorial](obscuro-roots-and-carry-2026-11-18.md) · [Distinct-board diagnostic](rc1-distinct-carried-worlds.md)

The private belief has a separate memory limit. V6 compresses at four million distinct boards, keeps 262,144 active and sets aside up to 262,144 disjoint boards for recovery. In the predecessor's 32 matched first-overflow forks, doubling the active sample to 524,288 changed three losses into wins and five wins into losses. Including draws it cost two points overall, with a paired 95% interval from −25 to +12.5 percentage points. [Reserve implementation](submitted-v5-hard-deadline-reserve.md) · [First-overflow fork results](../results/sketch5-obscuro-overflow-fork-2026-11-19-v2/summary.json)

## Testing a selective refresh

Black's archived turn 52 after an unseen rook promotion illustrates the question. Search carried 3,176 paths matching Black's history, had 569,661 compatible boards and chose Kc8. The trace records zero fresh roots. It does not record which of the carried paths contained the rook. We registered a reconstruction that counts this directly and examines twelve independent losses with earlier within-game comparisons. If independent samples of the private belief agree that the relative danger of two moves differs substantially from what the carried paths imply, an experimental switch supplies up to 128 fresh boards. All original paths are retained. [Archived turn](../results/sketch5-v6-covered-solve-2026-11-21-v1/match/overlap-2243502023-black/black.jsonl.gz) · [Design and thresholds](../benchmarks/v6_threat_refresh/design.md) · [Pinned cases](../benchmarks/plans/sketch5-v6-threat-refresh-2026-11-21-v1.json)

### Sketch5 result

All 25 private positions across 13 games were replayed. The full pool counts agreed with the live trace on every target. The frozen binary and disabled experimental binary agreed on eight opening decisions at fixed work. Of the twelve held-out losses, the survey completed on ten and fired on three. Two alerts concerned the archived move. One met the full diagnostic criterion, against a requirement of three. None of twelve earlier comparison turns fired. All twelve reconstructed searches already included at least one way the played move could lose the king immediately. The protocol stopped before strength games. [Full results](../results/sketch5-v6-threat-refresh-2026-11-21-v1/summary.json) · [Linux parity](../results/sketch5-v6-threat-refresh-2026-11-21-v1/parity.json)

In the illustrative Black position the original move reproduced. The reconstructed tree had 1,076 matching paths covering 863 distinct boards. None had a white rook on b8. The full private pool put a rook there on 6,926 of 569,661 boards (1.22%), and the separate uniform sample had four in 256. The possibility was available to the belief filter. The archived live tree's exact contents were never saved.

| Black move | Immediate king exposure across full compatible boards | Exposure across carried paths | Exposure under final reach weights | Actual reply on referee board |
|---|---:|---:|---:|---|
| Kc8, played | 15.54% | 2.97% | 7.59% | Rxc8 |
| Ke6 | 7.12% | 0.28% | 0.47% | King survives the reply |

Both private distributions ranked Ke6 safer. Ke6 was available and avoided immediate capture in the real game. Black was down to a bare king against a rook, bishop and two pawns, so none of this establishes that Ke6 would have saved a game point. The reach-weighted child utilities were −0.924128 for Kc8 and −0.924099 for Ke6. Those values are continuations under the sampled model, not the root regret policy used to commit the move. [Private reconstruction, including all legal actions](../results/sketch5-v6-threat-refresh-2026-11-21-v1/case-00/turn-52.json)

One independent case illustrates when a refresh could matter. Black played h5–h4 in control-2243502003-white. The carried paths rated h5–h4 safer than g3–h3 (14.88% versus 18.81% immediate exposure). The full private board set reversed the ordering (15.46% versus 9.58%), and the king move g3–h3 survived the next reply on the referee board. The strength implication remains open. Before another width experiment, measure whether changing the choice between two similarly valued moves can earn terminal points with clocks and both private histories preserved. [Qualified case](../results/sketch5-v6-threat-refresh-2026-11-21-v1/case-02/turn-55.json)
