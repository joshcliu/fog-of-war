# Confirmation of v12-rc10 and v12-rc11 against rc9, as packaged

Plan `arena-route-v12-rc10-confirm-def-2026-12-07-v2` (`plan.json`, sha256 dffa11bd...8a52). Sketch5,
2026-12-07, 07:47 to 11:24 UTC, 22 lanes, 600 games at 180+2, seeds 2906000001 on. Three packages on the same
seeds against `release/v12-def` (rc9 with the opening lines off, zip sha256 56a07053...2d3a). All 600 games
played; no failure, no forfeit.

| Arm | Package | Score | Minus R9 on shared seeds | Draws | Lowest final clock |
| --- | --- | --- | --- | --- | --- |
| R9 | `v12-rc9` (live in the arena) | 45.0% [38.8, 51.5] (62-56-82) | | 56 | 42 s |
| R10 | `v12-rc10` (zip 47627580...291f) | 52.8% [47.2, 58.5] (84-43-73) | +7.7 [-1.0, +16.5] | 43 | 51 s |
| R11 | `v12-rc11` (zip 75bada3c...a022) | 50.5% [44.5, 56.5] (81-40-79) | +5.5 [-3.8, +14.5] | 40 | 50 s |

R11 minus R10: -2.2 [-10.2, +6.0].

By the plan's rule both builds are fit to hand to the owner: no failure or forfeit, no final clock under
10 s, difference to rc9 above zero. By colour: rc9 as White (line qh) 52.5%, rc10 and rc11 as White without a
line 62.5% and 55.0%; as Black rc9 and rc10 with line eb 37.5% and 43.0%, rc11 without it 46.0%. The
no-repeat rule replaced a move 1.36 and 1.29 times a game at a mean cost of 0.005 and 0.001 and cut the
threefold draws from 54 to 40 and 36.

Which of the two is recommended was fixed in the plan to be read from the arena. Record at 11:25 UTC
(`analysis/arena_record.py`, public data): rc9 has played 104 games, performance 1879 [1814, 1945] against
v11's 1939 [1890, 1990]; rating 1886, rank 12. As Black against teams ranked 1 to 25 it has 12 points of 27
(44.4%), where v11's rates by rank band give 63.5% on the same games: 19.1 points below, past the plan's mark
of 10. **The recommendation is rc11, the build with no scripted line.** (As White against ranks 13 to 25
rc9 has 48% of 20 where v11 had 70%; both rc10 and rc11 drop that line.)

Neither build claims `TOP5_GOAL.md`'s criterion 1 (65% against `v12-def` with the lines off).

Files: `rows.jsonl` (sha256 bc66faba...a432), `score.txt`, `games.txt`.
