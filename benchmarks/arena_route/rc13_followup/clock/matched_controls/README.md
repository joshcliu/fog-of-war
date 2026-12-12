# Matched ordinary-clock controls for the T2 field

Each opponent faces four versions of the same castling-fixed worker. The peer study supplies the two T2 arms. This companion runs the two ordinary-clock arms and grades all four jointly. RC13 rewards positions with a hidden attack on the opposing king. The RC12 configuration disables that bonus. T2 caps the first ten own moves at 3.5 seconds and changes the later clock formula.

| Candidate clock | RC12 settings | RC13 settings |
|---|---|---|
| Ordinary | R12stock, scheduled here | R13stock, scheduled here |
| T2 | R12T2, peer study | T2, peer study |

The full design has 200 games per cell against submitted v10 and 100 per cell against each of submitted v9 and v8. Comparisons share the candidate seed, opponent seed and seat. Reversed-color games keep RNG streams tied to the player, as in the peer study. Each game starts from the standard position and can reach a different opening.

The controls wait for the existing 2,000-game validation to finish and for the other scheduler to reserve its lanes and launch both arms against each opponent. The controls then run eight safety games and use up to 24 additional idle, leased lanes. The joint grader verifies the external ledgers against replays and both seat headers. It reports separate clock and attack-credit effects within each opponent, their interaction, and uncertainty across color-swapped seed pairs.

[Protocol](protocol.json) · [Grader](paired.py) · [Peer experiment](../../../release/plan_candidate_t2_v10.json)

The active dispatcher accepts both relative and absolute output paths when verifying the peer's real launch arguments. It passed the package and plan checks on Sketch5. The initial dispatcher was retired before any games. [Verified queue and current validation standings](../../../../../results/arena-route/rc13-t2-matched-controls-20261130-v2/verified-queue.json)
