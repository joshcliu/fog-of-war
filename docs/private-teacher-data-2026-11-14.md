# Frozen-teacher private-history data

Registered experiment: `sketch5-private-teacher-2026-11-14-v2`.
Protocol: `benchmarks/plans/sketch5-private-teacher-2026-11-14-v2.json`.
Output: `results/sketch5-private-teacher-2026-11-14-v2`.

Collection closed November 14 at 02:25:58 UTC. All 512 games reached a terminal outcome, with zero forfeits or cutoffs. An independent audit passed both qualification games, all 512 private replay histories and all 18 source pins. The 38,146 eligible moves include 21,405 at ply 40 or later. The 380 emergency moves still update private memory and supply no imitation target. The frozen teacher won all 64 games against each of the two simple opponents. Its 384 self-play games yielded 198 White wins, 124 Black wins and 62 draws. These games generated the dataset. [Full review](../results/local-private-teacher-collection-review-2026-11-14-v2/review.json) · [Two-seed fit](private-teacher-fit-design-2026-11-14.md)

The preceding streaming-history study failed late-game availability. The next
architectural milestone is a useful policy that can act from its private history
without requiring a nonempty set of enumerated boards. Earlier public proposal
networks and self-play pilots did not qualify for this role. This experiment
collects consistent teaching decisions from the unchanged selected release.

## Collection

There are 512 new games: 384 frozen-teacher self-play games, 64 against a private
visible-capture baseline and 64 against private uniform moves. Both colors are
covered. The split is fixed before play: 384 training, 64 validation and 64 test
games, with the same opponent proportions in each split. Both player streams in
a game stay in the same split. No archived public game or failed model is reused.

The teacher is the byte-frozen local v5 / arena v4 package, reached through the
previously qualified private JSON interface. It receives observations and its
own moves, never referee positions, opponent moves or outcomes. It uses its
normal adaptive budget and a charged 180+2 clock. The executed, guarded move is
the imitation target. Raw search probabilities are not substituted for the
actual commit policy. Book, search and retained completed-search decisions are
eligible; emergency actions remain in the history but are not training targets.

Separate audit files retain reference positions. No training input contains
them. Games censored by the registered 384-ply cap have no invented outcome.
Terminal results can later initialize a critic, but these teacher outcomes are
not claimed to be values under a different student continuation policy.

## Controls and gates

Local mocked-actor checks exercise all three opponent arrangements, independently
replay the private histories, reject altered observations and verify cleanup.
Two fresh 24-ply native qualification games precede collection. Every collection
game is retained and independently replayed by the collector. A separate closed
audit is required before fitting.

The data gate requires all 512 games accounted for, at least 400 terminal games,
10,000 eligible teacher decisions, 2,000 eligible labels at ply 40 or later, and
at least 80% of teacher decisions eligible. Any runtime, clock or provenance
failure stops new admissions for review; no discarded cases or retries.

Use up to 32 parallel games on Sketch5, each pinned to four logical CPUs across
two physical cores in one NUMA node. Initializations use two shared startup slots.
Memory admission reserves 12 GiB per lane and 32 GiB on the host; the supervisor
enforces 128 GiB aggregate RSS, four hours total and 1,200 seconds per game. No
GPU is needed for collection. These are throughput-oriented research resources,
not a claim of arena hardware equivalence.

## Path to a checkpoint

A pass only qualifies data. The next separately registered stage trains two
recurrent private-policy seeds using the existing 23-plane private-event GRU,
with validation-only checkpoint selection and a frozen whole-game test split.
Unlike proposal models, its deployed policy will not automatically mix in 10%
uniform legal moves. CPU legality/latency and actual games must qualify it;
imitation accuracy alone is not playing strength. Strong-opponent population
training and optional regularized rollout search remain later stages.

No model fit, candidate match, default change or arena upload is authorized by
this data protocol. The existing submission remains immutable. The goal is
active and unachieved; this study is a substantive new data path toward it.

The recurrent fitter is prepared at `benchmarks/private_teacher/fit.py`, outside
the running collection's source manifest. Local checks passed private sequence
equivalence, future-observation invariance, exclusion of labels from actor inputs,
retention of emergency moves in memory, unlabeled censored outcomes and finite
gradients. No weights were trained. The fitter requires a separate registered
protocol and a passing independent full collection review.

Pre-dispatch review found that V1’s large color seed offset overlapped later
games’ seed values. V1 was never uploaded or launched. V2 uses disjoint adjacent
color seeds with a ten-value stride and entirely fresh qualification/game ranges.
The unexecuted V1 protocol is preserved; no outcomes were observed or rerolled.
