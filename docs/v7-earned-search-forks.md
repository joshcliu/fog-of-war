# Did directed search save games when it changed the move?

Across the 26 decisions, the original moves earned 41.5/104 and the changed moves earned 43/104. Each decision was played four times per move. The average change in points was +1.4 percentage points, with an opening-clustered 95% interval of -13.0 to +13.8.

| Original move outcome | Changed move wins | Changed move draws | Changed move loses |
| --- | ---: | ---: | ---: |
| Win | 17 | 5 | 16 |
| Draw | 2 | 3 | 2 |
| Loss | 20 | 0 | 39 |

On the first preregistered stream alone, original moves scored 11.5/26 and changed moves 12/26. 6 losses became wins and 5 wins became losses. Over all four streams, the changed move earned more points in 9 positions, the same in 9, and fewer in 8. Forfeits across both arms totaled 0.

Both branches paid the original recorded time for the decision. The candidate continued with the faster updater, 128 fresh boards on carry and directed reply search. Its opponent used submitted v7. Each pair started with the archived board, both private observation histories, repetition counts and clock banks. The runner verified historical belief counts and restored the candidate's recorded search-credit balance. It cloned both rebuilt search trees, model states and reserve pools before committing either action. The historical in-memory trees were unavailable. Timed search and future play can vary across streams. Several source games contributed more than one fork, so the transitions cannot be added up as distinct historical games saved.

## All 26 switches

Each two-letter outcome is from the side making the switch. For example, L/W is a loss with the original move and a win with the changed move. Columns follow the four preregistered future streams in order. Opening seeds and colors identify the original games.

| Opening seed | Side | Move | Original | Changed | Old points / 4 | New points / 4 | Paired outcomes |
| --- | --- | ---: | --- | --- | ---: | ---: | --- |
| 4229230002 | white | 17 | d2b3 | a3a4 | 2 | 1.5 | L/L, L/W, W/D, W/L |
| 4229230002 | white | 34 | e1e3 | h2g1 | 4 | 4 | W/W, W/W, W/W, W/W |
| 4229230005 | black | 30 | f8f7 | f8f4 | 2.5 | 3.5 | L/W, W/D, D/W, W/W |
| 4229230011 | white | 22 | e2f4 | e2d4 | 0 | 0 | L/L, L/L, L/L, L/L |
| 4229230016 | black | 43 | b7b6 | b7b5 | 0 | 0 | L/L, L/L, L/L, L/L |
| 4229230019 | black | 31 | e7c7 | h6h5 | 0.5 | 1.5 | L/W, L/L, L/L, D/D |
| 4229230019 | white | 33 | a5a6 | h4h5 | 0 | 0 | L/L, L/L, L/L, L/L |
| 4229230022 | white | 17 | h2h3 | c4d3 | 3 | 2 | W/W, D/L, D/D, W/D |
| 4229230023 | black | 32 | c6c8 | f7f5 | 0 | 0 | L/L, L/L, L/L, L/L |
| 4229230027 | white | 30 | d3d2 | d3b3 | 2 | 4 | W/W, W/W, L/W, L/W |
| 4229230027 | white | 32 | b4b5 | b3c3 | 3 | 3 | W/L, L/W, W/W, W/W |
| 4229230028 | black | 18 | c8d7 | c4c3 | 1 | 1 | W/W, L/L, L/L, L/L |
| 4229230028 | black | 20 | c8e6 | c8g4 | 0 | 0 | L/L, L/L, L/L, L/L |
| 4229230028 | white | 17 | f3h4 | c4e5 | 0.5 | 2 | L/L, D/W, L/W, L/L |
| 4229230028 | white | 39 | e2d1 | e2b5 | 1 | 4 | L/W, W/W, L/W, L/W |
| 4229230031 | black | 15 | a6a5 | f8d8 | 1 | 1 | W/L, L/W, L/L, L/L |
| 4229230031 | black | 17 | f6e5 | c6e5 | 1 | 2 | L/W, L/L, L/L, W/W |
| 4229230031 | white | 20 | g2f1 | f3h4 | 3 | 1 | W/L, W/L, L/L, W/W |
| 4229230035 | black | 16 | e7g7 | e8d8 | 2 | 1 | W/L, L/W, L/L, W/L |
| 4229230035 | white | 21 | e3f4 | d2f3 | 2 | 1 | W/W, L/L, W/L, L/L |
| 4229230039 | black | 18 | g7c3 | f8d8 | 0.5 | 2.5 | L/W, D/D, L/W, L/L |
| 4229230042 | white | 16 | d2d3 | d2d4 | 2 | 1 | L/W, W/L, W/L, L/L |
| 4229230044 | white | 25 | h5h2 | a2a3 | 3.5 | 0.5 | D/L, W/D, W/L, W/L |
| 4229230045 | black | 11 | e4c3 | f7f6 | 3 | 3.5 | W/W, W/D, W/W, L/W |
| 4229230046 | black | 11 | g7f6 | a7a6 | 3 | 1 | W/L, L/W, W/L, W/L |
| 4229230047 | white | 13 | c2b4 | a3b4 | 1 | 2 | L/L, W/L, L/W, L/W |

[Preregistered protocol](../benchmarks/plans/sketch5-v7-earned-forks-208-2026-11-23-v1.json) · [Terminal results](../results/sketch5-v7-earned-forks-208-2026-11-23-v1/result.json) · [Independent replay audit](../results/local-v7-earned-forks-review-2026-11-23-v1.json)
