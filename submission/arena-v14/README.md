# Fogitos v12-rc17

Submitted Fogitos v7 (Tactical 32) with the changes described below. Everything not mentioned,
including the two placement networks and the standby move, is unchanged from v7.

**Tree growth.** In v7 the solver thread re-takes the tree lock as soon as it releases it, and the
two expansion workers need the same lock. Across 1,511 logged one-second searches they made a median
43 attempts between them and the search expanded a median 66 positions. Here the workers announce
that they are waiting, the solver steps aside, and after each pass it stays off the tree for
3 times that pass's duration. One-second searches expand a median of about 3,000 positions.

**Engine request.** v7 values the children of a position with `go depth 1` at MultiPV 256, which
re-searches the move list once per move. The bundled Stockfish 14 is rebuilt from the packaged
sources with one added command, `evalmoves`, that runs the same quiescence search once per legal
move. On 600 game positions it returned the same values (median difference 0 centipawns) about
2.75 times faster. The modified files are in `sources/stockfish14/patched/`. Stockfish is GPLv3.

**History table.** Remembered observation histories are keyed by a 64-bit hash of their text
instead of the text, which cuts that table from millions of entries to a few hundred thousand
because its pruning now finishes, and child positions are built before the tree lock is taken.

**Board weights.** Each search starts from a set of boards that fit what we have seen. v7 and v8 weigh
them by a prior that is half even and half the previous search's solution; in logged games that second
half gave the true board under a tenth of an even share in more than half of the searches. Here each
board carried over from the previous search also remembers how plausible the opponent's last moves were
on that board, judged by the engine's own values for the positions those moves led to, and the prior is
50% that plausibility, 25% the previous solution and 25% even.

**Belief update.** After each opponent move the set of compatible boards is rebuilt. An exact pre-check
now skips moves the new observation rules out before the resulting board is built, and boards are
generated on three threads while the main thread removes duplicates. The resulting set is the same;
large updates take less than half the time.

**Clock.** v7 and v8 search for at most one second a move and usually finish with most of the three
minutes unused, while the leading arena bots spend four to seven seconds a move for their first thirty
moves. Here the search limit is (clock left after the belief update - 30) / 20 seconds, at most 8 and
never below 1, with set-up time counted against it. The number of compatible boards kept before sampling
falls with the clock (14,000 per second left, never below the sample size), so that a belief update
cannot cost more than a fixed share of the time left.

**Carried boards.** Each search keeps at most the 256 most plausible boards carried over from the
previous search that fit what we have seen, and the 256 likeliest of the others. v7 and v8 keep all of
them; one search in six then starts from more than 4,096 boards and spends its time setting up.

**Move model.** v9 draws the boards it adds to a search evenly from everything that fits what we have seen, and once more than 10,000 boards
fit, the true one was among its search boards in about one search in seven against other teams. Here every compatible board also carries a
weight: the probability of the opponent moves that lead to it. That probability comes from `model/policy.bin`, a table of 31,588 weights fitted
to 840,000 moves of the top 30 bots' saved arena games (the chance of each legal move from the piece, its squares, the move number, what it
captures, what attacks the squares involved, what the piece attacks from its new square and whether the move leaves the king capturable), mixed
for the first 14 moves with `model/book.bin`: how often each move was played from exactly what the mover could see (8,621 views; at most 80% of
a move's probability), and always with 10% of an even spread so that no move is ruled out. The belief update multiplies and adds these weights
and keeps the 100,000 heaviest boards, which also bounds its cost (worst update 19 s in 400 test games against 71 s for v9).

**Search boards.** v9's boards stay as they are: up to 256 carried over from the previous search, weighed by the engine's plausibility of the
opponent's moves. Beside them each search takes 128 boards (the 96 heaviest for certain, 32 from the rest by priority sampling) from the whole belief by weight; a
drawn board that is already carried keeps its tree. The prior over all of them is
30% v9's plausibility, 15% the previous solution, 35% the move-model weight each drawn board stands for, and 20% even.
A build that used only the drawn boards scored 59% against v8 where v9 scores 68%: the table is fitted to other teams' play and gives the threats
of an opponent that plays by our own engine about half their true chance, which v9's plausibility does not. On held-out arena games the drawn
boards alone contain the true board far more often than an even draw (85% against 45% of turns when 101 to 10,000 boards fit).

**King check.** After the search, the chance that each move leaves our king capturable at once is measured over every compatible board, by
weight. The searched move is replaced when the search's own boards understated that chance by at least 0.02 and another move is better by at
least 0.02 once both are re-read with the measured chance. In test games this replaced about one move in 400.

If either model file cannot be read the bot plays as v9; if a weighted update fails, v9's update runs instead.

**Belief repair (new in v11).** When no tracked board fits a new observation (the true board was dropped when the belief was trimmed), the tracked boards are altered to fit it: seen squares are made to match and displaced enemy men go to unseen squares. Up to v10 the bot then played its standby moves without a search, usually for the rest of the game. That happened in 0.3% to 4% of test games against v8, v9 and v10, all 29 of them lost, and in one of v10's first 16 arena games. On 82 such decisions replayed both ways the value given up on the true board fell from 0.23 to 0.07 a move and the king was left capturable in 0% instead of 8.5%.

v10-rc19 with one change. The v11 screen against v10-rc19 (800 games) found no setting that clearly beats v10's own at its base, so this candidate adds only the repair, which acts in the games v10 otherwise loses without a search.

**Engine values in the belief (new in v11-rc12).** When the belief is updated after an opponent move, the engine values every move the opponent could have made on each of the 2,000 heaviest boards (one pass a board, about 0.2 ms, at most 0.8 s an update), and four terms of those values (the value, the shortfall from the best move capped at two pawns, is-best, within 0.03 of best) join the table in the probability of each move, at twice the weights fitted on arena games. On our own 32 arena games against the top ten, replayed, the true board is then among the 256 heaviest on 80.1% of our turns instead of 74.7% (median rank 66 instead of 141), the chances the belief gives that a move loses the king add up to 12.3 lost kings instead of 7.7 where 18 were lost, and the belief no longer runs empty in the one game where v10's did.

**Research base for v12 (worker fast57: fast56 with the castling repair and the fresh-roots option FOW_POSTERIOR_ROOTS).** The settings of submitted v11 (rc12c). New, off unless set: `FOW_GADGET_KL=l` prices the opponent's choice among its root information sets at l per nat instead of leaving it free (Greek Gift's KL soft gadget; see `fast_eval/prepare.py`). Not a release candidate.

**Research base 3 (worker fast58).** As base 2, plus, off unless set: `FOW_HISTORY_FILE=model/history.bin` makes every board of the belief remember the opponent's last four moves on its heaviest way in, and adds to the move model one of 361 fitted weights for how a move relates to them (the same man again, a move taken back, a shuffle in progress; early or late in the game). On held-out arena games the weights add 0.086 nats a move to the table among the moves we cannot tell apart, and 0.22 from the mover's move 41 on. Not a release candidate.

**Research base 4 (worker fast59).** As base 3, plus, off unless set: `FOW_HISTORY_SHARE=s` (a board reached in several ways forgets its remembered moves unless the heaviest way in holds at least s of its weight) and `FOW_KEEP_RATE=r` (the boards kept after a belief update fall with the clock, r per second left and never below 5,000, so that a large belief cannot run the clock out). Not a release candidate.

**Research base 5 (worker fast60).** As base 4, plus a what-if switch that is never for a release: `FOW_TRUTH_LIFT=k` multiplies the true board's weight by k when the search draws its roots from the belief (it needs the match runner's truth file). It measures what a sharper belief would be worth to the search. With the switch unset the worker behaves as fast59. Not a release candidate.

**Worker fast61.** As fast60, plus `FOW_ROOTS_EVEN=x` (off by default): with fresh roots, the sampled part of the root draw is taken in proportion to (1-x) times a board's weight plus x times the mean weight, and each drawn board stands for its weight over its chance of being drawn. Settings unchanged from v12-base5.

**Worker fast62.** As fast61, plus `FOW_MODEL_MIX=m` (off by default): inside the tree the opponent plays, at each of its nodes, (1-m) times its own strategy plus m times the fitted move model's probabilities there (table and engine terms on the children's values) when our side is solved; its own regrets are updated as before. Settings unchanged from v12-base6.

**Worker fast63.** As fast62, plus `FOW_MODEL_CUT=c` (default 0.05; only acts when `FOW_MODEL_MIX` is set): in the two solver passes that use the model's share of the opponent's play, a model move with a chance below c is not walked on its own; the moves below c give their whole chance to one of them, drawn afresh at each visit, so the passes see the same model on average and no longer walk the whole tree (fast62: 1.6 to 1.8 times the time per solver iteration). `FOW_MODEL_CUT=0` is fast62. Settings unchanged from v12-base7.

**Worker fast64.** As fast63, plus `FOW_PIECE_CHECK` (0 = off and nothing measured, the default; -1 = measure and log; 1 = may replace the move): after the search and the king check, the pawns the opponent's reply can win at once after each root move are averaged over the whole belief by weight and over the search's own boards by their prior; a move whose loss the search's boards understate by `FOW_PIECE_GAP` pawns (0.75) is replaced by the move that re-reads best when that move is better by `FOW_KING_GAP` and no likelier to lose the king. Settings unchanged from v12-base8.

**Worker fast65.** As fast64, plus `FOW_MODEL_ATTACK=x` (0 to 1, off by default): an opponent node in the tree counts as attacked blind when 40% or more of its moves leave its king capturable only by men the mover cannot see. At such a node the model's engine terms read those moves at the mean value of the node's other moves (the opponent's engine does not know the king is lost there), and the model's share of the opponent's play is the larger of `FOW_MODEL_MIX` and x. With `FOW_MODEL_MIX` unset and x = 1 the tree's opponent is unchanged except where it is attacked blind, where it plays the fitted move model, which leaves the king about as often as arena bots do. Settings unchanged from v12-base9.

**Worker fast66.** As fast65, plus `FOW_MODEL_ATTACK_FROM=a` and `FOW_MODEL_ATTACK_FULL=b` (our own turn numbers, both off by default): the blind-attack share used in a search is `FOW_MODEL_ATTACK` times 0 before turn a, rising in a straight line to 1 at turn b. Sides leave their king under an attack they cannot see far less often early in a game (arena: 3% in the first 20 plies, 9% in plies 20 to 39, 23 to 26% after; v11: 1% before ply 40, 9% to ply 79, 23% after). Settings unchanged from v12-base10.


**Opening lines.** `player.py` plays a few scripted first moves (`FOW_OPENING_LINES=1`; 0 gives submitted v11's play exactly). As White 1.d4 and then, half the games each, 2.c3 and 3.Qa4 (a check on the diagonal Black's d-pawn has left), or 2.Qd2, 3.Qe3, 4.c4 and 5.cxd5 (if Black retakes with the e-pawn the e-file is open to its king). As Black 1...c5 and, if a white pawn was seen on d4, 2...e6, 3...exd5 and 4...Qa5 (after 1.d4 c5 2.d5 e6 3.e4 exd5 4.exd5 the king can be checked from a5 and on the e-file and no move parries both). The queen moves from a square the opponent usually cannot see; if the reply leaves the king capturable the game is over, otherwise the search takes over. Every scripted move is checked against the bot's own view and a line is dropped the first time a condition fails. `FOW_LINE_WHITE` and `FOW_LINE_BLACK` choose other lines or shares (a3, a4, b, q; e, d). The mix was chosen in a 320-game screen against v11 (`runs/v12-lines-screen-v11`): at once, a3 won 17 of 40 games, q 22 of 40, e 50 of 80.

**Opening defence.** The same lines are played against us in the arena (Farsight wins about a fifth of its games with them). In our own turns 1 to 12 (`FOW_KING_OPENING=12`) the king check is stricter: the chance of losing the king at once is the larger of its share of the belief by weight and three times its plain share of the compatible boards (`FOW_KING_OPENING_COUNT=3`), a move carrying 0.1% or more of it (`FOW_KING_OPENING_GAP`) is replaced by a safer one that re-reads better at ten times the usual cost, and a move is also charged for its trap exposure (`FOW_KING_TRAP=0.05`): the share of boards on which the opponent could next give a check we would not see, less the largest share a single reply answers. Replayed on the lines that beat v11, the worker keeps its king in 30 of 30 decisions (v11: 11 of 30) and avoids the position with two unseen checks 6 times in 6. With `FOW_KING_OPENING=0` and `FOW_OPENING_LINES=0` the package plays as v11 does.

**Line veto (worker fast69).** A line's scripted move is no longer played unseen by the worker. The wrapper sends it with the turn as a proposal; the worker searches as usual and its king check reports the chance of losing the king at once after the proposed move and after the safest move, read as it reads its own moves (in the opening: the larger of the weight share and three times the plain share of boards, plus the trap exposure). The wrapper plays the scripted move only if the first exceeds the second by less than `FOW_LINE_VETO` (0.03); otherwise the worker's own move is played and the line ends. Found in play: against an opponent that answers 1.d4 with ...c5, ...e6 and ...Qa5, as Farsight and Ex Republics do in the arena, line q's fourth scripted move (1.d4 c5 2.Qd2 e6 3.Qe3 Qa5 4.c4) left the king in a check it could not see, ten games in ten (`runs/v12rc4-against-rc3`). `v12-rc3` and `v12-rc4` have that fault; `FOW_LINE_VETO=0` gives their behaviour. The tolerance is the worker's own trade in the opening (a chance r of losing the king costs 11 r of value) for a line worth about 0.3 of value; at 0.005 (`v12-rc5`, smoke only) the veto also stopped line q's 4.c4 against v11, where ...c6 and ...Qa5 are possible on 0.4% of the boards. Line q is now played only against 1...d5: it needs that pawn, and after 1...c5 or 1...c6 the queen leaving d2 opens the diagonal to a queen that can already reach a5.

**White plays one line (v12-rc7).** The two 400-game runs against v11 (`v12-rc3` 70.6%, `v12-rc6` 69.1%) agree on the White lines: 2.Qd2 (line q) scored 75% of 192 games, 2.c3 and 3.Qa4 (line a3) 64% of 208. a3 never springs once Black has a pawn on c6 (107 games, 53%) and twelve times the queen was taken on a4 by a bishop on d7 it could not see; q wins at once in three games of four against ...c6 with ...Nf6 and against ...e6 with ...Nf6, which are two thirds of v11's replies. The default White line is now qd alone: q, plus one branch. After 4...dxc4 line q had nothing left (36 of the 192 games, 33%); if Black's pawn already stands on e6 (16 of those 36) qd plays 5.d5, and taking that pawn with the e-pawn opens the e-file to the queen on e3 as 5.cxd5 exd5 does in the main line. Every scripted move still passes the line veto. `FOW_LINE_WHITE=a3:1,q:1` gives `v12-rc6`'s play; worker, engine, model and all other settings are `v12-rc6`'s.

**Two scripted moves that had no point (v12-rc8).** Found in `v12-rc7`'s smoke and the logged runs. (1) As White, when a black pawn is seen on c5 at the third move (1.d4 d5 2.Qd2 c5), 3.Qe3 led nowhere: the veto refuses 4.c4 once a queen can reach a5, and ...cxd4 gains a move on the queen (line q: 14 games, 36%; the five White games `v12-rc7` did not win at once in its smoke were all of this kind). qd now plays 3.dxc5 there and the search takes over; the queen on d2 shuts the diagonal to e1 and takes a queen that comes to a5. (2) As Black, line ea plays ...Qa5 after ...exd5 only if a white pawn was seen on c4 or e4 from the pawn on d5, that is, if a pawn retakes. After 3.Nc3 exd5 4.Nxd5 the check was met by Bd2, the queen went back and the knight stayed: 24 games, 17%. `FOW_LINE_BLACK=e` gives the old line. Everything else is `v12-rc7`'s.

**Lines our view can vouch for (v12-rc9).** v12-rc8's White line moved its c-pawn with the diagonal from a5 to our king open and nothing of ours looking at a5: after 1.d4 d5 2.Qd2 c6 3.Qe3 Qa5 the scripted 4.c4 loses the king (30 White games of 30 against a test opponent that plays that order), and the order has been played in the arena. White now plays line qh, only after 1...d5: 2.Qd3, 3.Bd2, 4.c4, 5.Qe3, 6.cxd5. After 1...d5 a black queen cannot stand on a5 before our fourth move, and from the third move on the bishop on d2 shuts that diagonal and sees a5, b4 and c3; the queen leaves d3 for e3 only with f4, g5 and h6 seen empty from the bishop and no knight seen on f5, and takes on d5 only with a black pawn seen on e6, so that the e-pawn's retake opens the file onto its own king as in rc8. Against rc8's order the c-pawn still appears at move four, where v11 answers it with ...e6; the move more is the queen's, afterwards. Three branches differ from the line as screened (qg, `runs/v12lines10-screen-v11`: 69.0% of 200 games, White 63.5%, 46 White games of 100 won at once, no king lost): after 2...c5 seen, 3.dxc5 and 4.Bd2; after 4...dxc4 the line ends and the search retakes; after 6.cxd5, if our pawn is taken and the pawn on e6 still stands (a knight took, which hits the queen from a square we cannot see), 7.Qd3. As Black, line eb: the queen goes to a5 only after the exchange on d5 with a white pawn seen ready to retake and our pawn taken, when White's four moves are all known; rc8's sortie at move three without the exchange, onto a square whose attackers we cannot see, is gone. And with FOW_LINE_GUARD=1 no scripted move is proposed once a man has come to a square one of our home pawns on the a, b, f, g or h file looks at (a bishop on b4, a knight on g4 or b4, a bishop on g5 behind which ...e6 would lose the queen): the search, which knows of it from the belief, moves instead. Worker, engine, model, defence and veto are v12-rc8's.

**No repeat (v12-rc10, worker fast72).** A game is drawn when a position stands a third time, and the search does not see the game's past: at the root a move that completes a repetition is valued like any other, so in a level position with nothing found the bot shuffled. Fogitos drew 17% of its arena games, nearly all by repetition from level material and mostly against lower-ranked teams it otherwise beats three times in four; the other top teams draw 3 to 8%. The worker now keeps the placement of our own men at the start of each of our turns. With `FOW_NO_REPEAT=2`, after every other stage has chosen the move: if it would set our men up a third time as they stood before and the search's value is not below -0.15 (`FOW_NO_REPEAT_FLOOR`; when we are clearly worse the draw stands), the best move that does not is played instead, provided its value re-read with the exact chance of losing the king at once is within 0.05 (`FOW_NO_REPEAT_SLACK`) and that chance is no higher. Against submitted v9 with the lines off (400 games, `runs/v12nr-vs-v9`): 67.5% against 63.2% for the same build without the rule on the same seeds (+4.3 [-3.5, +12.0]), drawn games 18 against 45. `FOW_NO_REPEAT=0` gives `v12-rc9`'s play; worker otherwise rc9's, engine, model, lines and defence unchanged.

**White plays no scripted line (v12-rc10).** In v12-rc9's first 89 arena games the White line (1.d4 d5 2.Qd3 3.Bd2 4.c4 5.Qe3 6.cxd5) did not win a single game at once (0 of 45 White games; the Black line 3 of 44), and rc9 scored 64% as White where v11 had scored 68% against stronger opposition. Against an opponent that does not fall for it the line costs: rc9 against the same build without lines, 200 games an arm (`runs/v12rc9-lines-vs-def`): both lines 47.5%, the White line alone 47.8% (49.5% as White against 57.0% without it), the Black line alone 52.8%, no line 51.0%. Our own older builds fall for it (46 White games of 100 won at once against v11), the arena's teams do not. `FOW_LINE_WHITE=none`: White searches from the first move, as v11 does; the opening defence, the Black line and the line veto are unchanged. Unsetting it gives rc9's White play.

**Fog terms (v12-rc15, worker fast91).** The search values every leaf with the whole board in sight and its opponent replies knowing where our men are, so what lives on not being seen is worth nothing to it. Three terms put that back, each off unless set: the fog shelter (`FOW_LEAF_SHELTER`: a price per line to our king along which we cannot see), runners (`FOW_LEAF_RUN`, `FOW_LEAF_RUN_THEIRS`: our advanced pawns the opponent does not see, and theirs that we do not, once the heavy pieces thin out), and the unanswered check (`FOW_SLIP` with `FOW_LEAF_SILENT`: an attack on the king from the fog keeps its chance of winning at once when the search looks past it, rising from our move 8 to 24). The unanswered check alone, at the dose with the stronger mechanism. Set here: {"FOW_LEAF_SILENT": "0.25", "FOW_SLIP": "1"}. Everything else is v12-rc10's: Black's opening line, the opening defence, the line veto and the no-repeat rule.

**Learned leaf values and fresh roots (v12-rc17, worker fast92).** Two changes on v12-rc15's settings. (1) `FOW_FOG_VALUE=1` with `FOW_FOG_FORM=2`: a leaf's engine value is put through a form fitted on the results of 40,000 of our own fog games and 737 arena games: a lead counts about half as much with all men on the board and more than the engine says when few are left, with material counted again on top late. (2) `FOW_POSTERIOR_ROOTS=cold`, `FOW_WEIGHT_ROOTS=128`, `FOW_WEIGHT_TOP=0`, `FOW_ROOTS_EVEN=0.5`, `FOW_GADGET_KL=0.15`: every turn's search starts from 128 boards drawn afresh, half of them evenly and half by the belief's weights, with no subtree carried over, and the opponent's choice between its root positions is priced (Greek Gift's published recipe).

**Memory guard.** Expansion stops for the rest of a search once remembered observation histories
plus live tree nodes reach 9,000,000, or the worker's resident memory reaches 2,600 MiB.

Run `bash build.sh` to verify the payload, then `./run.sh`. For a reproducible seed and a per-turn
log use `./run.sh --seed 42 --metrics /tmp/fogitos-turns.jsonl`. The defaults in `launch.py` can be
overridden with the environment variables named there.

Native sources are under `native/`; rebuild with
`c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain`.
