# Public expert-policy data qualification

The CPU-only foundation passed on Sketch5 in 16.25 seconds, using eight
disjoint four-logical-CPU lanes and no GPU. All 1,910 source games have both
players in the saved November 12 top-20 leaderboard snapshot, playing the
versions active in that snapshot. No new games were downloaded for this stage.
The original collection and its 1,929 pinned inputs stayed unchanged.

Both players' privately generated legal-action sets matched the referee on all
186,596 decisions. The exporter retained 44,756 decisions from 778 games with
at least one top-five actor. Wins, draws and losses are retained; outcome and
opponent identity are not input features or selection criteria.

An independent fetched audit rechecked every teacher row against its private
history, own castling rights, en-passant eligibility, clock, chosen move and
legal actions. It also independently reconstructed the grouping and split.
All eight synthetic rules fixtures passed. On the 19 teacher perspectives in
the first 16 qualifying game IDs, replacing hidden fields did not change the
export, three prefixes matched full-game encoding, and all 95 deliberate
corruptions were rejected. These controls qualify this input boundary; they
do not establish model accuracy or playing strength.

| Split | Game groups | Teacher decisions |
|---|---:|---:|
| Train | 228 | 32,454 |
| Validation | 50 | 5,380 |
| Test | 54 | 6,922 |

Groups join identical full/first-24-ply trajectories and successive encounters
of the same team/version matchup within 30 minutes. The latter contributed
1,062 links across the full collection. No grouping or seed was changed after
seeing these counts. This is a game-group holdout, not an unseen-teacher or
unseen-opponent evaluation. Common shorter opening prefixes can still occur
across groups, so later prediction reports should separate the opening phase.

| Teacher | Train moves | Validation moves | Test moves |
|---|---:|---:|---:|
| Greek Gift | 1,894 | 522 | 419 |
| Farsight | 318 | 214 | 0 |
| Knight Vision | 10,020 | 1,850 | 1,553 |
| Decent Chess Bot | 10,736 | 1,505 | 2,610 |
| Strongly Invisible | 9,486 | 1,289 | 2,340 |

Farsight has only 14 source games and no test examples under the frozen split.
Do not reroll to fill that gap or claim a test result for that teacher. Family,
game, teacher perspective and turn weighting will keep long games from silently
dominating, but does not create equal coverage across teams.

No model, search integration, match, default change or submission was made.
The next bounded experiment is a separately registered comparison of private
action priors, with current observation versus additional stale-memory inputs,
fixed training choices, grouped prediction checks and CPU latency qualification.
Public chosen moves support imitation; they do not supply the players' search
distributions, regrets or behavior-policy probabilities. Those targets still
require our own instrumented actors. Keep the public and private corpora separate.

Evidence:

- Protocol: `benchmarks/plans/sketch5-public-policy-foundation-2026-11-12-v1.json`.
- Output: `results/sketch5-public-policy-foundation-2026-11-12-v1`.
- Independent review: `results/public-policy-foundation-review-2026-11-12-v1.json`.
- Export manifest and split: output `inventory.json` and per-lane `receipt.json`.
- Review reader: `benchmarks/public_policy/fetched_review.py`.

The selective upload helper now permits explicitly hash-pinned files from
`data/public-top20-*` collections. They are excluded from blanket uploads;
an existing remote public input with different bytes is refused. No credentials
or arbitrary data directories are included.
