# Sketch5 game data inventory

The November 23 census found **165,901 distinct finished move histories and 8,582,891 plies** in the matched local and Sketch5 archives. A ply is one move by one player. Every indexed game now has a local source. [Game index](../results/local-sketch5-game-inventory-2026-11-23/games.jsonl.gz) · [Counts and exclusions](../results/local-sketch5-game-inventory-2026-11-23/summary.json)

| Source | Distinct games | Plies | What we have |
| --- | ---: | ---: | --- |
| Refereed match replays | 23,287 | 2,038,908 | Moves, final result, both players’ actual observations, referee board and both clocks at every ply |
| Reinforcement-learning collections and evaluations | 142,363 | 6,531,693 | Complete moves and results. Most training batches also retained the learner’s private inputs and decision targets |
| Student rollouts | 253 | 12,304 | Complete moves and results. Two histories also occur among the refereed matches |

The canonical source files and packed training arrays occupy 2.67 GB, excluding separate player logs. The 2,236 distinct tensor packs report 3,494,157 learner decisions. A spot check replayed 19 games (717 plies) through the referee, checked legal moves, terminal outcomes and final boards, and verified 322 learner decision digests where recorded. The move and result census covers every indexed game. The deeper reconstruction check is a sample. [Training data audit](../results/local-sketch5-game-inventory-2026-11-23/learning-audit.json) · [Storage breakdown](../results/local-sketch5-game-inventory-2026-11-23/storage.json)

## Scope and access

The read-only census scanned 684 Sketch5 study directories under the remote results root and compared corresponding local data. It includes scored forfeits with recorded moves and move-limit outcomes. The key is the SHA-256 of the complete sequence of UCI moves from the starting position. This collapses duplicate copies and repeat plays with identical moves. Divergent forks count separately and can share a long prefix. There are 77,668 distinct first-eight-ply sequences. The total excludes public arena records, score-only summaries, zero-move or unfinished records, and 10,177 stored continuation records whose full prefix was not established by the scan.

Each JSON line in the compressed game index gives a move digest, outcome, ply count, opening prefix and a source path in `localFile`, relative to `results/`. For batch formats, `gameIndex` selects the element of the source file's `games` array. Four source inventories in the same directory preserve the alternative copies. The sync recovered 1,354 previously missing games, with 474 MB of replays and associated evidence. The recovered histories were individually checked against the server index. [Recovery record](../results/local-sketch5-game-inventory-2026-11-23/recovery.json) · [Scanner](../scripts/sketch5_game_inventory.py) · [Index builder](../scripts/summarize_sketch5_games.py)

## Which games to use

For belief prediction, the 2.04 million annotated match plies support direct supervision from a player's observation history to the hidden board. Use referee truth only as the target. The earlier v6 simulated-belief fit used 797 training games. The RL corpus offers broader pretraining, though the older policies produce a different distribution of positions. Hold out opening families, fork ancestry and opponent versions when testing transfer. [Earlier training data and evaluation](v6-simulated-belief-2026-11-21.md)

For the slow-update study, start with the 4,297 fully recorded games (356,376 plies) in v7-named studies. Identify the frozen v7 seat from match provenance, then match turns to player logs or reproduce the updates from private histories. Across all eras, 19,786 match histories have a nearby player or metrics log and 2,831 have an embedded search measurement. These two sets may overlap. File presence alone cannot tell us how long a particular belief update took. [Slow-update profile and experiment](v7-belief-update-tail.md)

## Version-qualified training corpus

The archived matches yielded 14,965 distinct full games with verified Fogitos v4-or-later lineage on both seats. Another 8,648 cached arena replays met the top-30 and both-versions-at-least-v4 rule. Together these provide 2,226,369 plies with private observations and referee labels. The 142,363 older RL histories have their own file. [Dataset, evidence and loader](../data/quality-games-2026-11-23/README.md)
