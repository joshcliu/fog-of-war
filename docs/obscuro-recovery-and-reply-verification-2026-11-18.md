# Belief recovery and tactical verification on reconstructed Obscuro

The opponent throughout is the frozen Linux reconstructed Obscuro binary from the sampled-overflow 50-game study. Its playing configuration is the one uploaded as arena v5. The control uses the same configuration on the study build. Each eligible variant plays the same twelve fresh seeds in both colors against the frozen executable. Each game has a 180+2 clock and its own four-thread CPU lane. Search carryover, Stockfish 14 and the 256-root replenishment target are enabled in every seat.

The preceding matched experiment produced three empty-belief forfeits and four king losses in the deployed configuration. The failures suggest two mechanisms that can be tested separately.

- **Recovery** remembers the latest small exact checkpoint before overflow. When the retained belief becomes empty, it replays recorded sightings and own moves, exploring hidden continuations in randomized depth-first order. It can resume ordinary search as soon as the attempt completes with at least one current endpoint. The attempt can spend up to one sixth of the remaining bank, capped at 20 seconds with a two-second reserve. The native reference's observation and terminal filters also apply during replay. The experiment tests whether reconstructed support is useful for subsequent play.
- **Verification** samples up to 1,024 compatible boards and counts immediate king exposure for each legal move. If the solver's preliminary favorite and a safer alternative disagree, it directs some expansion opportunities to the surviving branch in existing search worlds where the other move loses. The native solver continues choosing the move and valuing both risks and rewards. Sampling, selection and extra expansions use the existing search allowance. The procedure cannot add a threat absent from every existing search world.
- **Combined** enables both changes. The control and every candidate have the same search carry rules. Recovery clears the old tree when it installs a reconstructed belief.

The three archived exhaustion games and one tactical replay are development cases. Recovery must restore at least one failed belief. Verification must distinguish the played queen capture from a safer alternative in the 380-board position, and a native regression fixture must exercise the change inside the expansion worker. Each admitted arm gets one safety game per color before the balanced full-game screen. All forfeits count. Promotion would require separate confirmation and opponent checks.

[Protocol and frozen inputs](../benchmarks/plans/sketch5-obscuro-transfer-2026-11-18-v1.json) · [Runner](../benchmarks/obscuro_transfer/study.py) · [Original 200-game comparison](obscuro-roots-and-carry-2026-11-18.md)

## Completed diagnostic results

Linux regression tests and five fixed-work comparisons with the frozen binary passed. Replaying the three forfeits matched all earlier live belief counts. The replay searches spent 20.0, 15.0 and 9.5 seconds respectively and returned zero complete current boards. The full 380-board scan assigned immediate king loss to 60 boards for Kxf2, 64 for Kh1, and all 380 for every other legal move. Kh1 was the escape on the actual board. Both candidates missed their respective admission rules. The runner stopped before safety or strength games.

[Sealed development cases](../results/sketch5-obscuro-transfer-2026-11-18-v1/diagnostics.json)

A separate study keeps a larger random sample when the initial enumeration overflows. The same frozen Linux binary plays at 262,144, 524,288 and 1,048,576 retained boards. Every setting keeps the same 256-root search target. Six safety games gate 72 fresh games against baseline reconstructed Obscuro, with 15 additional private replays of five historical overflow games from a different seed set. [Retention protocol](../benchmarks/plans/sketch5-obscuro-retention-2026-11-19-v1.json)

The retention study passed all six safety games. The first verified Sketch5 snapshot had 33 full-game workers and 15 private-replay workers on 48 disjoint CPU lanes. [Safety results](../results/sketch5-obscuro-retention-2026-11-19-v1/safety.json)

## Completed retention comparison

Sketch5 completed all 72 scored games and all 15 private replays. Each seat used the identical frozen executable. Each candidate setting faced the shipped retention setting on the same twelve seeds in both colors. The baseline row is the designated candidate seat in self-play.

| Boards retained | Points | W–D–L | Games with observed candidate overflow | Candidate empty-belief losses | Candidate clock losses | Opponent forfeits |
|---:|---:|---:|---:|---:|---:|---:|
| 262,144 | 7/24 | 6–2–16 | 5 | 2 | 0 | 1 |
| 524,288 | 15.5/24 | 15–1–8 | 4 | 1 | 1 | 5 |
| 1,048,576 | 14.5/24 | 13–3–8 | 3 | 1 | 1 | 4 |

All candidate exits attributed to empty beliefs have the native empty-belief error in the forfeiting seat's stderr. In historical game 1747051017 as Black the baseline stopped after 54 observations. Both larger settings processed all 56 and retained one compatible board at the final observation. All settings finished the other four private histories. This establishes an avoided empty belief on a common trajectory. The replay ends before a new move or game outcome can be measured. [Three-width results and replay receipts](../results/sketch5-obscuro-retention-2026-11-19-v1/summary.json)

The 2× arm gained 8.5 points over the mirror control. Seven of those points came from 17 matched seed/color cells where neither candidate seat logged overflow (10.5 versus 3.5). The opponent used the baseline width throughout. Timed parallel search can diverge even with identical settings. Selecting unactivated games after play is descriptive and cannot estimate the causal effect of retention. The registered paired 95% interval for the 2× score directly against the incumbent was 50.0%–79.2%. Each candidate size forfeited twice, so neither wider arm qualified for advancement. A follow-up aimed specifically at exhaustion could start both widths from identical private histories at the first overflow, preserving both players' clocks and search state and charging all extra work. [Game ledger](../results/sketch5-obscuro-retention-2026-11-19-v1/completed.jsonl)
