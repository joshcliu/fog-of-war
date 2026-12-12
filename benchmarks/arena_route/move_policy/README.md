# Move model: weighting compatible boards by how likely the opponent's moves were

The search starts from a sample of the boards that fit what we have seen. Up to v9 every such board
counts the same when the sample is drawn. Here each board carries a weight: the probability, under a
fitted model of how arena bots move, of the opponent moves that lead to it. The belief update
multiplies and adds these weights (a Bayesian filter), the least likely boards can be dropped, and the
search draws and weighs its boards by them: each move it takes 256 boards from the whole belief by
priority sampling on weight (the heavy ones for certain, the rest in proportion to weight), reusing the
part of the previous tree under any drawn board it already holds.

| File | Purpose |
| --- | --- |
| `policy.hpp` | The features of a move and the table lookup. Shared by the extractor and the worker (`fast_eval/prepare.py` copies it into `native/`). |
| `prepare_data.py` | Saved arena games to one line per move: position, move, square of the previous move. |
| `extract.cpp` | Features of every legal move in each position, which was played, and which the other side could not tell apart from it. |
| `train.py` | Fits the table (softmax over legal moves, L2, bots down-weighted to the second most common) and scores it on every seventh game. |
| `belief_events.py`, `belief_check.cpp`, `belief_report.py` | Replay held-out arena games through the weighted belief update and report where the true board stands among the compatible boards. |
| `book_build.cpp`, `book_probe.py`, `book_probe2.py` | The opening book (moves played from each view the mover had) and what it adds to the table, also for a bot left out of it. |
| `case_games.py`, `case_events.py` | Game numbers behind the replay test sets (to leave out of a fit), and replay cases as `belief_check` events. |
| `engine_values.cpp`, `train_engine.py`, `engine_terms_eval.py`, `own_games.py` | The engine's value of every legal move of the training positions; what those values add to the table when predicting moves (and the four term weights the worker uses); how well table and terms predict the bots of another set of games, such as our own. |
| `book_merge.py` | Adds the counts of several opening books into one (for example arena games plus our own). |
| `hist_extract.cpp`, `hist_probe.py` | Offline probe of move history: the relation of every legal move to the mover's own last moves, row for row with `.cand`, and what one weight per relation adds to the frozen table (also next to the engine terms, and as the weights file the worker reads from fast58 on: `policy::history_entry`, `FOW_HISTORY_FILE`). |
| `view_values.cpp`, `view_fit.py` | Engine values of every legal move on the board as the mover can believe it (unseen men removed, or standing where last seen), and the fit that compares them with the true-board values on top of the frozen table. Negative result of 2026-12-04: true +0.104 nats, last-seen +0.036, seen-only 0. |
| `rerank_fit.py` (with `belief_check`'s `CHECK_DUMP=FILE`, `CHECK_DUMP_TOP`, `CHECK_DUMP_SAMPLE`) | Offline test of a score for how natural a candidate board looks, next to its weight: `belief_check` dumps at every turn the heaviest boards, a draw from the rest and the true board; the fit (an exponent on the weight alone, one weight per unseen man and square, or a small network) is judged by the true board's share on game sides it was not fitted on. |
| `net_extract.cpp`, `net_fit.py` | Offline test of a network as the move model: the board from the mover's side with what each side sees, the from and to square of every legal move (row for row with `.cand`), and a transformer or a cheap two-layer network whose from-to scores are added to the frozen table and engine terms. |
| `game_events.py`, `piece_risk_report.py`, `piece_loss_report.py` | Our own study games as events with a query before each move; how accurate the belief's chance of an attack on each of our pieces is, and how much chance it had given to the captures we lost material to. |

Build and run on the compute host (paths relative to the workspace):

    python src/move_policy/prepare_data.py runs/policy-v1/arena GAMES.jsonl.gz
    g++ -O2 -std=c++17 -I v7-fastNN/native -I src/move_policy src/move_policy/extract.cpp -o runs/policy-v1/extract
    runs/policy-v1/extract runs/policy-v1/arena < runs/policy-v1/arena.tsv
    python src/move_policy/train.py runs/policy-v1/arena runs/policy-v1/table-all.bin
    g++ -O3 -std=c++17 -pthread -I v7-fastNN/native src/move_policy/belief_check.cpp -o runs/policy-v1/belief_check
    python src/move_policy/belief_events.py GAMES.jsonl.gz --limit 300 > runs/policy-v1/events-300.txt
    runs/policy-v1/belief_check runs/policy-v1/table-all.bin 200000 0.1 < runs/policy-v1/events-300.txt > check.txt
    python src/move_policy/belief_report.py model=check.txt

Worker settings (all off unless `FOW_POLICY_FILE` names a table): `FOW_POLICY_MIX` (share of an even
spread mixed into the model, default 0.1), `FOW_BELIEF_KEEP` (boards kept after each update, heaviest
first; 0 = all), `FOW_WEIGHT_ROOTS` (boards drawn from the belief by weight for each search, default 256), `FOW_WEIGHT_TOP`
(how many of them are simply the heaviest boards; the rest are sampled from the remainder, default 0),
`FOW_KING_CHECK` (1 = replace a move whose chance of losing the king at once, measured over the whole
weighted belief, the search understated by at least `FOW_KING_GAP`, default 0.02; the measurement is logged either way),
`FOW_KING_AVERSION` (extra cost per unit of that chance when moves are compared) and `FOW_KING_PESSIMIST` (1 = take the
larger of the whole-belief chance and the share on the search boards); with either, a move is replaced whenever it carries
a chance of at least the gap and a safer move compares better by the gap.

Tried and dropped (2026-11-28): two further slots, "the piece moved was attacked by the man the other side has just
moved" and "the mover's most valuable man in danger, and whether this move saves it, captures something, or does
neither". Held-out gain over even among indistinguishable moves stayed at +0.413 nats (+0.412 without them); from the
mover's move 21 on the table predicts about 1.2 times better than even with or without them.

Engine values (2026-11-29, worker fast46, `FOW_ENGINE_TOP`): the table alone predicts a held-out arena move 1.51 times better than an even
spread among the moves we could not tell apart; with four terms of the engine's one-pass value of each move (the value, the shortfall from the best
move capped at 0.3, is-best, within 0.03 of best; weights 1.41, -3.98, 0.01, 0.18 on top of the fitted table) 1.68 times, and 1.32 against 1.18 from
the mover's move 21 on. Depth-2 and depth-3 engine values predict worse (1.59). Our own bots follow the engine about twice as closely as the arena's
(best scale 2 to 3 on the terms). In the belief update the terms are applied to the 2,000 heaviest boards that still fit (about 0.2 ms a board on
two engine processes): on 80 held-out game sides the true board is tracked on 97.7% of turns instead of 96.3% and is among the 256 heaviest on
82.4% instead of 79.2% (above 10,000 boards 49.0% instead of 41.6%, median rank 191 instead of 368); on labelled replays it is among the search
boards in 86.3% of searches instead of 83.7% and carries 14.7% of the prior instead of 13.8% (`analysis/truth_prior.py`).

Refit check (2026-11-29, `results/arena-route/sketch5/policy-refit-2026-11-29/`): on 10,065 held-out moves from the 1,128 games the top-20 teams played against each other at their
live versions (downloaded with `analysis/arena_fetch_field.py`), the shipped table, fitted on games up to 2026-11-23, predicts 1.50 times better than even and a refit that includes
those games 1.52 times (`train.py --recent-from GAME --recent-weight W`, `--score TABLE.bin`); per team the two agree, also for Team 319, which the shipped table never saw. No refit is shipped.
On our own 32 arena games against the top ten the shipped belief has the true board among the 256 heaviest on 74.7% of our turns and with engine values at doubled terms on 80.1%
(median rank 141 and 66); its chances that our move loses the king add up to 7.7 and 12.3 lost kings where 18 were lost, and to 17.4 when the chance is read as the larger of the weight
share and the plain share of boards (`FOW_KING_COUNT=1`, worker fast54; `analysis/arena_belief_report.py`).

Findings on keeping the true board (2026-11-29, `results/arena-route/sketch5/v11-screen/` and `repair-whatif/`): with 100,000 boards kept the true
board is still tracked on 96.3% of turns of held-out arena games (300,000: 98.2%, a million: 99.3%), but the larger sets cost too much clock: in games
a million boards meant a median 23 s and up to 145 s of belief updates (100,000: 5 s, at most 45 s), and scored -2.6 [-8.9, +3.9] against v10. Once the
true board has dropped out, the boards left are whittled down by each observation until none fits (in arena game xblht1eo: dropped at ply 39 when its
rank passed 100,000, one wrong board left by ply 47, none at ply 51). Up to v10 the bot then played standby moves and lost every such game (39 of 39 in
our studies, 0.3% to 6% of games). `FOW_BELIEF_REPAIR=1` (v11) refits the tracked boards instead; games with a repair scored 4.5 of 9 points in the
first 245 games of v11-rc1 against v10. Open: the stretch between the drop and the repair is played on a small, wrong set of boards, and the reserve
that can bring a dropped board back (`reserve.hpp`) only remembers the 32,768 next-ranked boards of the latest trim.

Findings on risk (2026-11-28, `results/arena-route/sketch5/policy-v1/` and `weight-v2/`): on other teams' arena games the belief's
chance that an unguarded piece is attacked matches how often it is then captured (7% - 10%, 15% - 18%, 52% - 39%). Against our own v9
the same estimates run at about half the true rate, for pieces and for the king, because v9 goes for our men more purposefully than
the bots the table was fitted on. Of the pieces lost to capturers we could not see (2.8 pawns a game), a quarter had been given under
10% and two thirds 30% or more. Every decisive game ends with a king left capturable, mostly from a position already lost on material.

Move history (2026-12-04, `runs/policy-hist/` on the host; see `GREEK_GIFT_TALK.md`): 361 weights on the mover's own last four moves add 0.086 nats a
move on held-out arena games (0.22 from the mover's move 41 on) and 0.059 on our own builds' games, also next to the engine terms. In the belief
(worker fast58, `FOW_HISTORY_FILE`) they did not improve the true board's standing: a board reached by several paths keeps only the heaviest path's
moves, and the true board then remembers a move that was not played on a fifth of its turns. `belief_check` reports this (`CHECK_HISTORY`,
`CHECK_HISTORY_SHARE`), and with `CHECK_THREADS=1` its output is reproducible, which a parity check between two worker builds needs.
An opening book extended with our own builds' games (`book_merge.py`) left the true board's standing unchanged (83.7% against 83.5% among the 256
heaviest on held-out own games).
