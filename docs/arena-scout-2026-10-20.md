# Public arena scouting — October 20, 2026

The strongest observed opening pattern is a restrained White opening and a
varied Black repertoire. The most useful tactical pattern is a visible piece
offered to the king while its defender remains hidden. These are hypotheses
for our bot, not evidence that copying moves makes it stronger.

## Evidence and selection

At 18:41 Eastern, the top four teams were Greek Gift v25 (2343 Elo),
Knight Vision v36 (2093, external), Strongly Invisible v37 (2052, staff), and
Decent Chess Bot v6 (2022). Ratings are team-wide across versions; this study
filters the games themselves to those exact active versions.

Source: [official public API](https://www.mit.edu/~6.7980/fow/api.html),
[leaderboard](https://www.mit.edu/~6.7980/fow/?tab=leaderboard).
The collector requested the newest 16 completed games per color per team,
regardless of outcome: 128 team/game observations, **110 distinct games** after
deduplication. The independently requested team/color pages have nearby but
different snapshot times. This is a recent convenience sample, not a random
sample of the whole tournament. Opponent strengths and schedules differ.

The analysis reconstructs every move with the official referee's board and
checks all resulting positions against the replay. Hidden boards are used only
for offline explanations. The bot prototypes receive their ordinary private
observations. Completed replays are cached and public requests are sequential,
paced at no more than one per second. No token is required.

## Openings

Counts below are out of 16 games for the indicated color.

| Team | White first move | Black first move | Castled by own move 10, White / Black |
|---|---|---|---|
| Greek Gift | d4 16 | Nf6 8, c6 7, Nc6 1 | 10 / 16 |
| Knight Vision | d4 11, c4 4, e4 1 | c5 10, d5 4, c6 1, Nc6 1 | 4 / 2 |
| Strongly Invisible | d4 12, c4 4 | Nf6 6, Nc6 6, c6 3, c5 1 | 6 / 13 |
| Decent Chess Bot | d4 16 | d5 6, e5 6, d6 2, e6 1, Nc6 1 | 9 / 7 |

All 16 first Black decisions within each team have identical recorded private
histories, including the initial observation. Thus the variety is not explained
by different visible board evidence. It still does not identify deliberate
mixing: clocks, randomized search, opponent metadata or cross-game state could
matter. Frequencies are not equilibrium probabilities or recommended weights.

Greek Gift's continuations also vary within identical private histories. After
1.d4, one shared history led to 2.c4 four times and 2.Nc3 four times. After
...Nf6, a shared history led to ...g6 four times and ...c5 three times.
Its ...c6 games all continued ...d5 on the second Black move; four then played
...Nf6, two ...g6 and one ...e6. Four of the eight ...Nf6 openings continued
...g6 and ...Bg7. These are coherent development plans, rather than evidence
for blindly forcing an entire sequence.

Greek Gift and Decent Chess Bot never moved the queen in their first three own
moves in this sample. The previous local c4/Qa4 experiment already failed to
improve the incumbent. The new observations do not justify reviving that rush.

## Tactical examples to study

**A mating net with a hidden defender.** In
[Greek Gift–HYPOTHERMIA](https://www.mit.edu/~6.7980/fow/?tab=arena&game=3md1r4uk),
White opened d4/c4/Nc3, advanced h4–h5, opened the h-file and castled long on
move 17. At **24.Qh8 Kxh8**, Black could see the queen but not White's rook on
h1. Capturing the queen exposed the king to that rook and ended the game.
An offline enumeration shows that every alternative also lost immediately on
the true board: this was already a mating net, not an avoidable greedy capture.
The browser replay was inspected at ply 47 in both Black POV and true state.
The replay cannot identify the winning bot's internal planning method.

The leader is vulnerable too. In
[Decent Chess Bot–Greek Gift](https://www.mit.edu/~6.7980/fow/?tab=arena&game=nwvhiq1w),
**70.Qh8 Kxh8** loses to the hidden rook on h3. Again, every alternative
also loses on the true board. The sampled 106 king-exposure endings include
**20 king captures: 12 queens, five rooks, two pawns and one knight**. Nine of
these 20 positions have no safe move, so the captures must not all be labeled
greedy mistakes. A defender must prevent those mating nets earlier.

**An actually avoidable poisoned capture.** In
[Lost Signal–Strongly Invisible](https://www.mit.edu/~6.7980/fow/?tab=arena&game=kfjqpp70),
White's **30.Kxf2** takes a queen but loses to the hidden rook on e2.
**30.Kh1** is immediately safe on the true board. That supplies a better
king-capture safety fixture, though safety on the true board does not prove
the move was identifiable as safe from White's private evidence.

**A captured pawn is evidence even when its captor disappears into fog.** In
[TA Baseline P–Greek Gift](https://www.mit.edu/~6.7980/fow/?tab=arena&game=abfzt0lq),
**17...Nxd3 18.Bc3** leaves White's king on e1 attacked by the knight on d3.
White sees its pawn disappear but cannot see the knight at the next decision.
That capture should preserve dangerous captor hypotheses in the belief, not
be treated as an unexplained empty square. This is an inference opportunity,
not proof that White could uniquely identify the knight.

**A rook controls an escape rank while other pieces approach.** In
[Greek Gift–Strongly Invisible](https://www.mit.edu/~6.7980/fow/?tab=arena&game=f3nri25n),
**37.Rh7**, followed later by **39.Ng3 ...Kb7**, wins because the rook on h7
is hidden from Black and controls b7. A static material evaluator may not fully
value an unseen long-range barrier to the enemy king's escape.

**Conventional development can precede a fog-specific finish.** In
[Greek Gift–IAmAVirus](https://www.mit.edu/~6.7980/fow/?tab=arena&game=xll31jnz),
White starts d4/c4, develops, castles on move 9, and wins after **47.Bf7 ...Kg6**.
The bishop on f7 is hidden before the king steps onto its diagonal; all other
moves also lose on the true board at this point. A good opening need not win
immediately to be useful.

Across all 110 distinct games, 106 ended with a capturable king and four with
threefold repetition; there were no timeout/protocol endings in this sample.
In **101 of those 106 losses**, at least one final attacker was hidden before
the losing move. In **69**, the losing king was already attacked before that
move. **28 positions had no immediately safe move on the true board**; the
remaining 78 had at least one. Thus a terminal hidden attacker does not by
itself prove a preventable last-move error. These figures describe the selected
games, not all arena play.

## Applications and boundaries

1. Test one opening change at a time. Our unmodified comparator opened ...d5
   in all 32 Black games across the previous knowledge screen and confirmation
   sets. A c6/Nf6 mixture is a concrete alternative to evaluate.
2. Consider complete development plans. Greek Gift's castling frequency makes
   development and king shelter worth measuring, but does not prove that a
   castling bonus improves search. Forcing a move without checking private
   evidence can make a coherent plan worse.
3. Build an opponent model for tempting king captures and hidden defenders.
   Defensive tests should cover the same motif. Retain a uniform opponent
   component; previous policy prediction gains did not produce strength gains.
   Separate avoidable captures from positions already lost before the last
   move. Penalizing a forced capture can only choose another loss.
4. Evaluate attacks by how hard they are to identify from the defender's
   information, while keeping a single action across indistinguishable states.
   Do not grant the runtime access to public replay truth.

## Local opening experiment

Two default-off native flags implement the first move only:
`--opening-d4` for White, and `--opening-black-mix` for an equal-probability
choice between c6 and Nf6 for Black. All later moves use the existing search.
Moves are checked against observation-derived legal candidates, and an
overridden search tree is discarded while the private history is retained.
The opening RNG is independent of the search RNG. `--seed` makes the choice
repeatable; a future arena launcher would need a varying per-game seed to
obtain a mixture across separate invocations. The existing fixed-seed launcher
has not been changed.

The predeclared screen has four seeds per affected color, each with a
same-color unchanged control: 16 games total, one at a time, using the same
frozen binary on both sides. Search cap 0.15 seconds, 256 fresh roots, 4096
retained worlds, official referee, 180+2 clock. Construction/maintenance can
make total decision time exceed the search cap. Seed pairs are interleaved;
timed search can still vary even when two runs select the same first move.
The opponent is our incumbent, not any downloaded top-team bot.

Only a variant scoring at least two more points than its four-game matched
control advances to eight fresh seeds plus eight matched controls. This small
screen alone cannot justify changing the default or estimate arena Elo.

All 16 games completed with no forfeits.

| Candidate | Candidate W–D–L | Same-color control W–D–L | Point difference |
|---|---|---|---|
| White 1.d4 | 2–1–1 | 2–0–2 | +0.5 over four games |
| Black c6/Nf6 mixture | 0–1–3 | 2–0–2 | −1.5 over four games |

The Black mixture sampled each opening twice. The matched-bootstrap intervals
for mean score gain were −0.75 to +1.00 for d4 and −1.00 to +0.25 for the
Black mixture. Four matched seeds provide very little precision. In two White
pairs the control also opened d4; differing outcomes there illustrate timed
search variability rather than an opening effect. Neither candidate met the
predeclared advancement criterion, so no confirmation batch was triggered.
**The incumbent remains unchanged.** The Black result argues against copying
just the first move without the leader's subsequent development plan; it does
not establish that c6 or Nf6 are intrinsically bad openings.

All 62 existing official/project tests, including the extended native opening
and belief-history checks, passed. Native undefined-behavior checks passed.
The two opening flags remain explicit experiments and were not uploaded.

Evidence: [study summary](../benchmarks/studies/arena-scout-2026-10-20.json)
and [compressed complete evidence](../benchmarks/studies/arena-scout-2026-10-20.json.gz).
The archive includes the public selection, replay hashes, all 110 replays,
analysis, the predeclared plan, all 16 local games and diagnostics, frozen
source and binary provenance, and analysis code. Native binaries are hashed,
not embedded. Public arena results and local synthetic results are separate.

## Belief reconstruction of the two h8 endings

Our tracker replayed only the losing player's observations and own moves,
with a one-million-position cap, retention of 4096 positions and seed 1. This
reconstructs our inference on that history, not the opponent's internal state
or the way our complete bot would have played. Truth is used only afterward
to measure coverage. Fractions below use uniform surviving worlds, not a
calibrated posterior.

* Greek Gift–HYPOTHERMIA: 62 exact feasible worlds, including the true board;
  no reductions. Kxh8 loses immediately in 44/62 worlds; every other legal
  move loses in all 62. So even exact beliefs support trying Kxh8 once this
  position has been reached. A blanket veto would be counterproductive.
* Decent Chess Bot–Greek Gift: 69 approximate surviving worlds after three
  reductions; the true board is absent. Kxh8 loses in 13/69 retained worlds,
  and all alternatives lose in all 69. This documents a coverage loss in
  this reconstruction, but it does not establish a different last-move choice
  or explain the arena bot's own reasoning.

Both findings strengthen the case for looking several moves earlier and
evaluating mating nets. Neither is evidence that a last-move risk penalty
would have saved these two games.

## Ongoing review

The [October 21 update](arena-scout-2026-10-21.md) adds 28 new games and an
exact-belief audit of an early invisible queen threat.

A daily 10:00 Eastern thread follow-up checks for meaningful new patterns or
experimental results. It should use these version-specific records to avoid
duplicate work, retain negative results, and report only useful changes or
blockers. It does not upload bots or silently promote an unvalidated variant.

Reproduce collection and analysis with:

```sh
.venv/bin/python benchmarks/arena_scout.py --output results/arena-scout-2026-10-20 --top 4 --per-color 16
.venv/bin/python benchmarks/analyze_arena.py results/arena-scout-2026-10-20
```

An existing collection directory resumes its frozen selection and cached games;
use a new dated directory for a fresh sample. The public replay IDs, complete
positions and observations, hashes, and selected leaderboard snapshot are
preserved with the study evidence.
