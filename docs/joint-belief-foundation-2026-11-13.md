# Joint hidden-placement foundation — November 13, 2026

The new component passes its engineering and synthetic checks. **It has not
been trained on real games, integrated into a bot or shown a strength gain.**
The preceding paired advantage learner remains a failed experiment; neither
seed is promoted or rerun.

## Question and implementation

Can a private-history model propose coherent hidden arrangements, including
arrangements outside a retained sampled belief? Existing hidden-square predictors
estimate marginal locations separately. This prototype instead predicts 64
placement tokens in sequence, conditioning each on the preceding proposed tokens.
The matched control has exactly the same parameters, initialization and private
history; it replaces those tokens with a constant START input. Both share the
same inventory constraints. The control is therefore prefix-independent in its
raw logits, while its count constraints still create dependencies.

`research/selfplay/joint_belief.py` implements both arms. The history encoder uses
23 private observation/action planes and nine deterministic sighting/age planes,
two 16-channel convolutions, and 64 recurrent units. A second 64-unit recurrent
decoder predicts no enemy or one of six enemy types on each square.

The inventory stream starts at the publicly known initial position. It counts
only the player's own legal captures, including en passant. Promotions preserve
unit count; unknown promotion types are not excluded. Samples preserve visible
pieces/emptiness, the remaining enemy count, one enemy king and mandatory pawn
promotion. They also use information in the visibility mask: an unseen pawn
forward square can prove enemy occupancy, while an unseen capture diagonal
proves emptiness. Prefix feasibility prevents using up required remaining slots.

These are **piece-placement proposals**, not certified compatible histories.
Enemy castling and en passant histories are not reconstructed. A nonempty sample
that matches the current observation may still contradict an earlier observation.
Nothing inserts these proposals into Misty's exact belief or bypasses a guard.
Those questions require a separate integration design after prediction succeeds.

## Completed qualification

All three preregistered local studies passed. They deliberately used one CPU
thread under the compute lock, separately from server strength experiments.

| Check | Result |
|---|---|
| Short-history rules/inventory checks | 534 private events; EP, castling and both promotions covered |
| Short-history sampling | 160 placements reproduce the official private observation |
| Archived training games | 32 games, both colors; 6,686 events and 3,343 labeled decisions |
| Archived-game sampling | 1,024 placements reproduce the official private observation |
| Leakage controls | Hidden boards, opponent moves, outcomes, identities and clocks can be redacted without changing inputs |
| Causality | Later history and later teacher tokens do not change earlier outputs |
| Decoder agreement | Sequential sampling and teacher-forced likelihood agree |
| Invalid inputs | 11 negative checks rejected |
| Group isolation | 13 synthetic grouping contracts passed |

The synthetic learning problem has only two equally likely hidden arrangements:
two knights or two rooks. After the fixed 300 updates, the joint model puts
99.970% probability on those two arrangements; the control puts 49.999% there.
Enumeration of all 25 allowed type pairs confirms normalization. This is a
representation/mechanics demonstration on a toy distribution, not a held-out
chess prediction result. Both synthetic checkpoints are labeled synthetic-only.

CPU p95 for 64 placement draws from an already encoded synthetic context was
11.71 ms joint and 11.12 ms control. This excludes prefix encoding and is not an
arena latency claim. The later gate measures prefix encoding plus sampling.

Protocols and outputs:

- `benchmarks/plans/local-joint-belief-foundation-2026-11-13-v1.json`
- `benchmarks/plans/local-joint-belief-export-2026-11-13-v1.json`
- `benchmarks/plans/local-joint-belief-grouping-2026-11-13-v1.json`
- Corresponding `results/local-joint-belief-*-2026-11-13-v1` folders
- `results/joint-belief-foundation-receipt-2026-11-13-v1.json` verifies all 55
  plan pins and archives output/checkpoint hashes. No failure artifact exists.

## Fresh data and next study

`data/public-top20-2026-11-13-v1` has a new official leaderboard snapshot. Its
unchanged, previously qualified collector selected 2,000 games without outcome
filtering. Both teams must be in that saved top 20, with their active versions.
There are 1,208 previously uncached IDs; the other 792 reuse earlier downloads.
Requests are separated by at least 1.05 seconds. Collection is still in progress;
the coordinator records its live PID/session and progress. No duplicate collector
or remote model job has been launched.

The data/learning design is frozen in
`benchmarks/plans/joint-belief-data-and-learning-design-2026-11-13-v1.json`.
Training uses only the prior collection's training split. Fresh evaluation
excludes every old ID and linked family, including shared full transcripts,
24-ply openings and paired team/version matchups within 30 minutes. The new
grouping implementation passed color-swap, transitive-link, version-separation,
outcome-invariance and old-holdout exclusion checks.

The intended comparison has two seeds, eight epochs and matched minibatches.
It requires at least 5% better post-opening joint likelihood with a positive
paired interval, no worse sampled overall/occupied-square Brier scores, exact
current-observation consistency and CPU prefix-plus-64-draw p95 below 250 ms.
An executable remote training protocol, resource assignment, complete data audit
and source/runtime pins must still be prepared before fitting. Passing this
offline comparison would permit an integration diagnostic, not promotion.

Sketch5 was reverified through the user's restored shared socket: the old paired
study is completed, its supervisor is absent, and the general status reader
reports no live historical worker. No credentials were retried. The newest
public snapshot still places arena Fogitos v4 at rank 22 (1708.44); the top-five
goal remains active and unachieved. Defaults, old checkpoints and paused
automations are unchanged.
