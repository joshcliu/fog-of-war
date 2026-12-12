# Greek Gift against Fogitos: what the games show (before reading their talk)

Written 2026-12-04. The owner asked for Greek Gift's presentation to be compared with our submitted v11 (rc12c)
and mined for v12 ideas. The recording is on MIT's Panopto and needs the owner's sign-in; until it is readable,
this is the comparison the data allows. Source: the 1,128 games the top-20 teams played against each other at
their live versions in late November (`results/arena-route/arena-2026-11-29/field/field-games.jsonl.gz`; 138 of
Greek Gift's, 118 of ours of which 70 were v10), read with `analysis/arena_team_profile.py`,
`analysis/arena_teams.py` and the clock tables in `SESSION_LOG_2026-11-29.md`.

## Side by side

| Per 100 games unless noted | Greek Gift | Fogitos | The rest of the top five |
| --- | --- | --- | --- |
| Score inside the top 20 | 82.6% | 54.2% | 56-70% |
| Exchanges that cost two or more points | 50.7 | 79.7 | 87-102 |
| ...by capturing into a recapture it had not seen | 10.9 | 29.7 | 22-32 |
| ...by moving a man into an unseen attack | 15.9 | 21.2 | 20-35 |
| ...a man that stood still, unseen taker | 15.9 | 22.0 | 20-29 |
| Points of material lost that way | 196 | 311 | 354-426 |
| Enemy kings taken | 76.8 | 51.7 | 51-70 |
| ...after an attack the defender did not answer | 50.0 | 27.1 | 31-43 |
| Own king lost | 11.6 | 43.2 | 29-38 |
| ...by walking into an unseen attack | 2.2 | 21.2 | 7-13 |
| King steps onto a square attacked only by unseen men | 0.2% of 864 | 3.6% of 633 | 1.3-2.4% |
| Unseen attacks on its king faced, per game | 0.41 | 0.73 | 0.53-0.75 |
| Unseen attacks on the enemy king made, per game | 1.08 | 0.66 | 0.63-1.39 |
| Score from level material at ply 60 | 80% | 52% | 58-69% |
| Score from three or more points behind at ply 60 | 58% | 18% | 0-25% |
| Seconds a move, moves 1-10 / 11-20 / 21-30 / 31-45 | 5.7 / 7.3 / 5.9 / 4.1 | 6.9 / 4.9 / 3.6 / 2.7 | - |
| Clock left at the end (median) | 15 s | 72 s | 61-247 s |
| First move as White; as Black | d4 every game; c6 or Nf6 | d4 or c4; d5 | - |

Three things separate Greek Gift from everyone, us included:

1. **It loses half the material everyone else does**, and above all it does not capture into a recapture it
   cannot see: 11 such losses per 100 games against our 30.
2. **Its king almost never walks into a hidden attack**: 2 per 100 games against our 21.
3. **It converts attacks**: 50 kings per 100 games taken after an attack the defender failed to answer, against
   our 27, while making only about 60% more such attacks than we do.

It also plays a fixed repertoire (d4 as White in all 69 games; ...c6 or ...Nf6 as Black) and spends its clock down
to about 15 s, most of it on moves 11 to 30.

## What our own tests say about the same three things

- Against v10 the largest single cause of losing the material race is the first item: 31% of the games we lose on
  material start with a capture into an unseen recapture, 23% with a move into an unseen attack
  (`SESSION_LOG_2026-11-30-review.md`). A belief-wide exchange check on the destination square is the direct
  counterpart and has not been built.
- The second item resisted every rule we tried: a stricter king check, a self-made-risk rule and "take the safer
  move at the first warning" all lost points. Greek Gift's 0.2% says the answer is not a rule on top of our risk
  number but a better picture of where the opponent's men are.
- Clock: moving time from the opening to moves 11-40 did nothing against v10, v9 and v8.

## What to look for in the talk

- How they represent what they do not know: a set of exact boards like ours, sampled particles, or a learned
  estimate; how many; how it is weighted by the opponent's likely moves.
- What they search and with what: depth, how leaves are valued, whether a learned policy or value is involved,
  how the opponent's replies are modelled.
- Anything explicit about captures and recaptures, king safety, or proving a square safe.
- How they hunt: what makes their attacks succeed twice as often as ours.
- Their opening book and whether it is tuned against specific teams.
- How they spend time, and whether they compute on the opponent's turn.
- How they tested: self-play, arena, scale.

## Our side, for the comparison

Submitted v11 is rc12c. It keeps the exact set of boards that fit what we have seen, up to the 100,000 heaviest,
each weighted by the probability of the opponent moves leading to it (a fitted table of 31,588 weights, an
opening book, and the engine's value of each move for the 2,000 heaviest boards), and rebuilds the set when it
runs empty. Each move it searches from up to 256 boards carried over and 128 drawn by weight, with a
counterfactual-regret solver over what each side can see and Stockfish's one-pass capture search as the value of
a leaf; in practice about two plies deep, 7 s a move early and 2 s late. A check after the search replaces a move
whose chance of losing the king the search understated. Nothing is learned beyond the move table, and nothing
adapts to the opponent during a game.
