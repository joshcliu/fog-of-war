# RC13 overnight field results, November 30

All 384 full-clock games and the separate 400-game v9 rerun finished. The overnight study selected no candidate. The strength ledger contains all 384 unique scheduled slots with zero forfeits or infrastructure failures. The separate v9 ledger contains 400 unique slots with zero such failures.

| RC13 variant | v10 points / 48 | v10 W–D–L | v9 points / 24 | v8 points / 24 |
| --- | ---: | ---: | ---: | ---: |
| Stock | 25.5 | 17–17–14 | 12.5 | 18 |
| Up to 0.5 s extra search | 24.5 | 17–15–16 | 17.5 | 21.5 |
| Material-dependent hidden-attack credit | 20.5 | 15–11–22 | 15 | 17.5 |
| Both changes | 19.5 | 12–15–21 | 16 | 18 |

The clock-only variant tied stock on outright wins against v10. Across both clock settings, the material-dependent credit reduced the observed v10 point rate by 10.4 percentage points (seed-paired bootstrap 95% interval −22.4 to +1.0). Each stock-vs-variant v10 outright-win difference had an interval spanning zero. The clock-only transfer gains had wide point-rate intervals too, −4.2 to +45.8 against v9 and −6.3 to +35.4 against v8. The v10 gate required at least 32 outright wins and 33 points out of 48, plus an improvement on stock.

The separate frozen RC13 vs submitted v9 match scored 244/400 points, with 210 wins, 68 draws and 122 losses. White scored 134/200 and Black 110/200. The 200-seed paired intervals were 56.6%–65.4% on points and 47.3%–57.8% on outright wins. The lowest final candidate bank was 37.6 seconds.

The independent 96-game all-turn clock study scored 13.5/24 against v10 to stock's 12, and 15/24 against v9 to stock's 15.5. Against v10, mean time per own move on matched trajectories rose from 7.00 to 7.47 seconds in moves 1–10, from 3.74 to 3.82 in moves 21–30, and from 2.30 to 2.31 in moves 46–60. The last comparison has 15 matched seats. The larger allowance changed actual early spending most.

In the overnight replay audit the clock-only arm reached a sustained three-point lead on moves 21 and 22 in six more of 24 games against v8 and two fewer of 48 against v10. Against v10, 12 seed-and-seat outcomes changed from draws or losses to wins and 12 changed from wins to draws or losses. These games shared starting seeds, and their trajectories could diverge at any decision. Attributing a particular result to a particular move would require replaying both choices from the same live state.

The other field tests also missed their gates. T2 changed time allocation by phase. It scored 18.5 vs 13.5 out of 24 against v9 (paired point-rate difference +20.8 percentage points, 95% interval +2.1 to +41.7), and 9 vs 10.5 against v10. The faster solver tied stock at 13/24 against v10 and 15/24 against v9. Discounting second visits tied stock at 13/24 and 13.5/24. In the outcome-model fork study, switching once when the model recommended doing so scored 29 vs 36 out of 60 starts against v10 and 34 vs 36.5 against v9. The v10 alternative went 26–6–28 W–D–L across the 60 starts. The separate stricter self-risk screen fell behind stock against all three opponents.

[Terminal field ledgers, reports and replays](../../../../results/arena-route/rc13-overnight-attack-clock-20261130-v1/terminal-field-and-ledgers.tgz) · [Overnight paired replay audit](../../../../results/arena-route/rc13-overnight-attack-clock-20261130-v1/final-phase-audit.json) · [Clock-only replay audit](../../../../results/arena-route/rc13-all-turn-clock-20261130-v1/final-phase-audit.json) · [Earlier v10 confirmation on the A3 worker](../../../../results/arena-route/sketch5/attack-confirm-v10/report.txt)
