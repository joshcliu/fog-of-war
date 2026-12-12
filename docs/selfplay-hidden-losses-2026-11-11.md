# What the neural policy's losses reveal

This is a passive analysis of all 384 games from the completed CPU control-check
cohort. It examines the original neural warm start and its fully completed
500k-decision continuation. It does not inspect unfinished CPU-cohort models,
change their training, or call an engine/policy. Inputs match the previously
passed independent audit. Both players consumed their private observations.

The analysis traces each eventual attacking piece through the referee replay,
then checks when that piece appeared in the losing player's private history.
Referee identity is an **after-the-game label**, not information supplied to the
policy: the player need not know which hidden piece moved or that an old pawn
became a queen. Every replayed piece map is checked, including captures,
en passant, castling and promotions.

## Findings

The following groups are descriptive, not paired causal interventions. The
models played different trajectories, and the final attacker may differ.

| Evaluation group | Losses | Current view certifies the fatal threat | Hidden attacker seen earlier | All fatal attackers never observed |
| --- | ---: | ---: | ---: | ---: |
| Warm start vs capture rules, 64 games | 26 | 7 | 16 | 3 |
| Continued policy vs capture rules, 64 games | 12 | 1 | 4 | 7 |
| Continued policy vs warm start, 128 games | 41 | 15 | 12 | 14 |

The remaining 128 games were against uniform random play: the warm start lost
one (a previously seen attacker), and the continuation lost none.

Against the earlier neural policy, the continued policy's king was already
attacked before its final move in **39 of 41 losses**. In 15 losses the current
private view was enough to certify the fatal threat. Of the 12 losses involving
previously seen hidden attackers, five attackers were last seen only one ply
earlier. A memory improvement could help some cases, but it cannot explain or
repair every current-view tactical mistake.

Against capture rules, the continuation reduced total losses from 26 to 12, yet
seven remaining losses involved an attacker never observed. Better retention of
visible pieces alone cannot resolve those cases. They require inference about
hidden moves, safer positioning, information gathering, or better strategy.

## Concrete examples

- **Visible danger, seed 79210110, Black, ply 41:** Black's king is on e7 and
  White's pawn on f6 is visible. The policy chooses `c8d7` with probability 0.709,
  leaving the king attacked. No reconstruction of a hidden board is needed to
  recognize this particular fatal threat.
- **Recent hidden knight, seed 79220031, White, ply 44:** the eventual attacking
  knight was visible on e5 at the preceding observation, then moved to hidden
  d3. White's king on f2 is attacked; the policy chooses `e1e7`. The actor could
  reason about possible knight destinations, but did not receive its true d3
  location. The replay's identity association is retrospective.
- **Unseen promotion, seed 79210101, White, ply 80:** the eventual attacker is a
  queen on b1. The same piece was last observed as a pawn on a4, 26 plies earlier.
  Calling this a remembered queen would be wrong. White chooses `h4g5`, leaving
  its king on e1 attacked after the hidden promotion.
- **Never observed rook, seed 79210101, Black, ply 35:** White's rook reaches h7
  without ever appearing in Black's private observations, attacks the king on e7,
  and Black chooses `a8e8` with probability 0.721. The private trajectory cannot
  be replaced by the full replay when judging what was knowable.

The course referee ends a game when the player who just moved has left their
king capturable. The statistics above follow that rule, not orthodox checkmate.
Action probabilities are sampling probabilities, not confidence estimates.
Truth-safe alternatives existed in 39/41 head-to-head losses and 12/12 losses
against capture rules; that does not prove those alternatives were identifiable
as safe from the player's information.

## Implications for the new architecture

Keep the current registered opponent-pool comparison unchanged. Visible-threat
failures are much more common against the neural opponent than the capture
policy, which makes opponent coverage an important question. These data do not
establish that the 25% historical mixture will solve it.

After that comparison, a bounded next architecture hypothesis could teach an
auxiliary, action-conditioned king-danger prediction from private history while
training the policy. It would need a separate protocol, no referee features at
inference, held-out calibration checks, equal-budget control, and game testing.
That is an untested idea, not an implemented guard or an automatic next launch.
The present evidence argues for testing both tactical learning and memory,
rather than assuming belief exhaustion or insufficient search explains a neural
bot that has neither an enumerated belief nor search.

## Reproduce

```sh
.venv/bin/python benchmarks/selfplay_foundation/analyze_hidden_losses.py \
  --review results/selfplay-control-check-terminal-review-2026-11-11.json \
  --output /tmp/selfplay-hidden-losses-new-review.json
```

The output refuses overwrite. [Recorded analysis](../results/selfplay-hidden-loss-analysis-2026-11-11.json)
contains every loss, private view, actual replay lineage, input review hash and
auditor hash. This analysis selects no checkpoint and supplies no training data
to the running cohort.
