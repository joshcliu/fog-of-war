# Public top-20 learning corpus

Completed and independently audited on November12: **1,910games,186,596plies**,
54,088,186replay bytes. Both played versions belong to teams in the frozen top20
snapshot. All reconstructed moves, private observations and clocks matched the
referee; all games had natural outcomes (1,776king-capturable,123repetition,
11fifty-move draws). The minimum observed request spacing was1.050seconds.
The complete manifest is `data/public-top20-2026-11-12-v1/manifest.json`; the
independent report is `results/public-top20-rules-review-2026-11-12-v1-final.json`.
Four injected corruptions of moves, views, clocks and results were rejected by
the reviewer. Subsequent export and model results are documented in
[the foundation report](public-policy-foundation-results-2026-11-12.md) and
[the model report](public-policy-model-results-2026-11-12.md). The model's
imitation coverage gate failed; a separate full-support exploration qualification
is described in [the V2 protocol](public-prior-foundation-repair-2026-11-12-v2.md).

The user authorized a large public replay download, conditional on both players
being in the top20. We freeze the current official leaderboard and additionally
require both played versions to match those teams' active versions in that
snapshot. Staff and external teams are included, matching the official ranking.
Rank is a selection-time fact, not a claim about each team's historical rating.

Collection: `data/public-top20-2026-11-12-v1/`. The frozen `plan.json`, raw
`leaderboard.json`, API documentation and `source.json` identify the selection.
The snapshot has Fogitos at rank20, active arena version4; this must not be
confused with the locally named frozen Fogitos v5 training payload.

The collector scans at most100pages of100completed-game metadata records,
newest first, following one fixed API cursor. It selects at most2,000unique
games, without outcome filtering. Only after verifying both team IDs and played
versions does it request a full replay. The same check is repeated on the
response. Cached replays are reused when available. Every request is sequential,
at least1.05seconds apart; 429/503 responses receive bounded backoff respecting
Retry-After. No private logs, team token or authenticated endpoint is used.

Source: [official public API](https://www.mit.edu/~6.7980/fow/api.html).
The raw documentation was retrieved directly after the browser search tool
could not open it. It confirms completed-game pagination, public replays,
team/version filtering and the one-request-per-second recommended pace.

`benchmarks/public_policy/collect.py` owns a collection lock, records its PID and
progress, validates replay identity/frame structure, and produces a hashed
manifest. It can resume a stopped download from its original cached pages and
selection; it refuses to rerun a completed collection. This is network/data
collection, not bot compute or a strength experiment. Full rules/private-view
validation is complete; family/duplicate grouping and a declared learning
protocol are still required before fitting.

Public replays expose the played moves, outcomes and each player's private
observations, but not the opponent's retained belief or search tree. They can
support private-history policy/value training and opponent modeling. Teacher
search values or our actual belief samples require separate instrumentation or
newly generated analysis, explicitly labeled as such. Referee board truth may
be used for reconstruction checks, never as information available to the actor.

Keep this corpus separate from the ongoing V2 instrumented collection and its
reserved splits. No public game is added to that registered model comparison.
A later training protocol must declare the feature boundary, treatment of
forfeits, opponent/version grouping, targets and held-out tests before fitting.
Downloading a strong team's decisions does not establish that imitating them
will produce a stronger bot, nor does a single observed move reveal the team's
mixed policy or evaluations of unplayed alternatives.

## Outcome-blind coverage census

The separately declared passive census is
`benchmarks/plans/analysis-public-top20-coverage-2026-11-12-v1.json`; result:
`results/public-top20-coverage-2026-11-12-v1.json`. It verified every replay hash,
used no outcome or true-board fields, and did not export model inputs or choose
a train/test split. All 1,910 eligible games remain present.

The games span November 9 at 21:23 UTC through November 12 at 05:54 UTC, with
138 distinct unordered team/version matchups. There are 1,896 unique complete
move sequences (14 duplicate games beyond their first occurrences). Joining
identical complete sequences or shared first-24-ply sequences yields 1,835
components; the largest contains eight games. These components are only a
leakage-control starting point, not independent opponent or chronological tests.

Coverage is uneven despite exactly balanced colors for every represented team:

| Snapshot rank | Teacher | Games | Decisions |
| --- | --- | ---: | ---: |
| 1 | Greek Gift | 58 | 2,835 |
| 2 | Farsight | 14 | 532 |
| 3 | Knight Vision | 290 | 13,423 |
| 4 | Decent Chess Bot | 306 | 14,851 |
| 5 | Strongly Invisible | 244 | 13,115 |
| 6 | Crimson Fog | 0 | 0 |
| 20 | Fogitos | 220 | 9,703 |

The active-version rule leaves no eligible Crimson Fog game in this bounded
sample. It also leaves little Farsight coverage. A future imitation model must
not describe the corpus as equally representing all top teams. The first five
teachers contribute 44,756 decisions; the whole corpus contains 186,596. Our
old arena v4 actions are present and should not silently become expert labels
for a model intended to improve on that policy.

At plies 4–200, there are 176,662 decision records and 162,626 distinct histories
of that actor's observations and own prior moves. Among 3,457 repeated private
prefixes, 1,262 have different subsequent chosen moves. This omits clocks,
teacher identity, seeds and internal search state, so it does not demonstrate
deliberate randomization. It does show why one observed action should be treated
as a sample, not a full target policy or proof that alternatives are mistakes.

The collection-stage recommendation was to freeze teacher selection and weighting,
group duplicate histories, and separate future-time or opponent generalization
from imitation of the same teacher distribution. A legal-action mask must be
derived from the player's own information, never referee truth. These are
design constraints. The later protocols linked above record their implementation;
this census itself did not register training or establish playing strength.
