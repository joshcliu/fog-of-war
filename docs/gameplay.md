# Arena observations — October 19, 2026

We inspected two completed games in the website's player POV and omniscient
views, and saved the public replay JSON locally in `data/replays/` (ignored).
These are examples that motivate experiments, not a statistical evaluation.

## Lost Signal v19 (White) vs Mist Opportunities v2 (Black)

[Replay 2z9k6skx](https://www.mit.edu/~6.7980/fow/?tab=arena&game=2z9k6skx)

Black won after 175 plies, reason **King capturable**. White's queen moved
between e1 and f2 while Black's queen maneuvered nearby in moves 35–41. Later,
White repeatedly shuffled a bishop and then its lone king while Black advanced
pawns, including a rook promotion on h1 at move 79.

The decisive sequence was **86...Ra6 87.Kb2 Ra8 88.Ka3**. Before the last move
(ply 174), White saw just its king on b2 and the eight adjacent empty squares.
The rook on a8 was invisible. Ka3 moved onto the rook's open file and immediately
lost. White still had about 152 seconds, so this was not a time forfeit.

Experiment motivated: retain plausible locations of unseen sliding pieces, and
measure whether accounting for low-probability lethal threats improves decisions.
The replay does not establish that White could uniquely infer the rook's location.

## Knight Vision v36 (White) vs Greek Gift v25 (Black)

[Replay srwtde94](https://www.mit.edu/~6.7980/fow/?tab=arena&game=srwtde94)

Black won after 57 plies, again **King capturable**. The public replay identifies
Knight Vision as White and Greek Gift as Black (the recent-results list displays
teams in a different order).

**28...Qxe4 29.Rc2** ended the game. At ply 56, Black's queen on e4 attacked
White's king on g2 along e4–f3–g2. The queen was invisible in White's POV. White
had just lost the pawn on e4, but that square became hidden, so the capturing
piece was not directly revealed. Moving the rook from d2 to c2 left the king
capturable. The remaining clocks were about 80 seconds for White and 45 for Black.

Experiment motivated: use disappearing own pieces as evidence when updating
possible enemy moves, then allocate more search to hypotheses that threaten the
king. A model that considers only currently visible enemies can miss this threat.
We cannot infer either bot's internal algorithm from the replay.

## Inspect locally

```sh
.venv/bin/python scripts/replay.py data/replays/2z9k6skx.json --ply 174 --view white
.venv/bin/python scripts/replay.py data/replays/2z9k6skx.json --ply 174 --view board
.venv/bin/python scripts/replay.py data/replays/srwtde94.json --ply 56 --view white
.venv/bin/python scripts/replay.py data/replays/srwtde94.json --ply 56 --view board
```

Download the replays again from the arena if using a fresh clone. Full board
positions belong in offline analysis, not in the agent's runtime input.
