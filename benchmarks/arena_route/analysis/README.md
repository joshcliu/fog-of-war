# Analysis scripts for the arena-route studies

Each script reads one or more run folders written by `search_time/runner.py`
(`games/*.row.json`, `games/*.json.gz`, `metrics/*.jsonl`) or by
`silent_check_suite/replay.py`, and prints a table. They run on the compute host
next to `referee.py` (they add `src` to the import path):

    python attack_audit.py runs/layer-v1

| Script | Question |
| --- | --- |
| `attack_audit.py` | What did replaced moves do on the true board; unseen attacks delivered and converted per game |
| `conversion.py` | How often plain v7 loses at once to an unseen king attack, by phase, board count, material, piece |
| `availability.py` | How often a real unseen king attack was available and taken |
| `attack_signal.py` | How well the bot's own board share identifies real attack opportunities |
| `risk_calibration.py`, `fatal_detail.py` | How often the searched move loses the king at once, by its own-king share; how much safer the safest move was |
| `empty_audit.py`, `overflow_audit.py`, `overflow_drivers.py`, `belief_growth.py` | When v7 overflows or loses track of the position and what it costs |
| `proxy.py` | Whether our own board count predicts conversion |
| `openings.py`, `openings2.py` | Plain v7's opening choices and results by line |
| `replay_compare.py` | Unsafe replies on the replay test set, a variant against plain v7 |
| `king_loss_census.py` | Arena games: how the losing move lost the king (unseen attack, stepped into attack, no safe move) and the material balance at that moment, by bot |
| `material_flow.py` | Arena games: pawns won and lost per game by phase, split by whether the capturing piece was seen and whether the victim walked in or stood |
| `style.py` | Arena games: how defended, exposed and hidden each bot keeps its pieces; outcomes of exchanges started by unseen capturers |
| `unseen_capturers.py` | Arena games: what the victim could have known about a piece that captured unseen |
| `loss_coverage.py` | Study runs: were the candidate's lost material and king lost on boards its search had in front of it? |
| `truth_weight.py` | Study runs: weight the search gives the true board relative to an even share (prior, reach part, plausibility part) |
| `move_predictability.py` | How well the engine's one-pass move values predict a bot's moves from the true board |
| `board_model_fit.py`, `board_model_fit2.py`, `board_model_calibration.py` | A fitted score for which compatible board is the true one, from static features of the board (search boards only; whole belief with a scan sample; calibration in the tail) |
| `board_model_fit3.py` | Does the search's own value for a board identify the true board better than the one-move engine value? (It does not.) |
| `weight_arms.py` | Study runs with the move model (`../move_policy/`): per arm, how often the true board is tracked and among the search boards, its weight and rank in the belief, set-up and update time |
| `weight_losses.py` | Move-model study runs: at each king-losing move, was the true board tracked and among the search boards, with what prior, and what chance of losing the king had the bot's own belief given the move |
| `king_risk_calibration.py` | Is the whole-belief chance of losing the king accurate over all turns, and how much of it does the bot take? |
| `lead_value.py` | What a material lead is worth between the two bots of a study, by ply, and which scale fits the search's tanh(centipawns / scale) |
| `study_score.py` | Any study run, also while it plays: per arm the score with a pair-bootstrap interval, failures, clocks, memory, and the games in which the candidate had no compatible board left or repaired its belief |
| `arm_groups.py`, `belief_cost.py`, `draw_material.py` | v11 screen: scores and clocks of groups of arms; belief-update seconds a game by boards kept; who was ahead when games were drawn or decided |
| `empty_games.py`, `empty_list.py` | Study runs: games in which the candidate lost its belief (every one was lost up to v10), and those turns as replay decisions for the belief-repair what-if |
| `unsafe_compare.py`, `unsafe_anatomy.py`, `unsafe_material.py` | King-attack replay set: a build's unsafe replies against a baseline build (paired interval, also where material is level); what the bot's own belief said about the moves it answered unsafely with; unsafe replies by material balance |
| `own_belief.py`, `king_walk.py` | Saved games replayed through the belief update: when the true board dropped out and whether the game turned there; where kings stand when games are decided |
| `arena_record.py` | Public arena API: a team's record for two versions by opponent rank, with a performance rating that adjusts for who each met |
| `loss_classes.py`, `king_trail.py` | Downloaded arena replays of our own games (run locally with python-chess): how each loss was decided; one game's king path with safe-move counts |
| `arena_fetch.py`, `arena_fetch_field.py` | Public arena API: one team's replays against the teams now ranked in the top N; the top teams' replays against each other at their live versions, packed in the form of the saved game sets (for refitting the move model) |
| `arena_review.py`, `arena_sides.py` | Those replays, on the true board: each game's material course, costly exchanges and king loss; then both sides measured alike (kings attacked and lost, men left en prise and taken, and how often an unattacked king steps onto a square attacked only by men it cannot see) |
| `arena_teams.py`, `study_sides.py` | The top teams side by side from their games against each other (unseen king attacks made and survived, king steps onto squares attacked only by unseen men, men left en prise, how lost games ended); the same measures for the candidate and the opponent of a study run |
| `arena_belief_join.py`, `arena_belief_report.py` | The same games joined with `belief_check` output: what our belief said at each costly exchange and lost king; and over all our turns where the true board stood, whether its king-loss chances matched the losses, and what piece moves into believed attacks netted |

The four arena scripts run from the main checkout (they need `vendor/mit-starter/referee.py` and
`data/quality-games-2026-11-23/`):

    .venv/bin/python ../fog-of-war-arena-route/benchmarks/arena_route/analysis/material_flow.py data/quality-games-2026-11-23

