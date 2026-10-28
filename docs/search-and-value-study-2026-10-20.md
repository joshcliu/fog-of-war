# Search allocation and learned leaf values

The incumbent is still native Adaptive. This round tests three ways to improve
general tournament strength, using the incumbent as the main opponent. Match
screens are in progress; none of these changes has established stronger play.

The motivation comes from the [previous study](arena-scout-2026-10-20.md): some
king losses became unavoidable several plies before the final capture. Final-move
vetoes and opening changes have not produced a reliable improvement. We are now
testing whether better search allocation or earlier leaf evaluation can help.

## The three experiments

| Track | Change | What would support it |
| --- | --- | --- |
| Root budget | Request 64 or 128 initial worlds instead of 256, with the same search time | More useful search per decision and stronger completed games |
| Threat search | Give one quarter of expansion attempts a shared information-set priority for latent king threats | Earlier discovery of tactical outcomes without excessive time or coverage costs |
| Learned leaf value | Blend a small fitted evaluator into Stockfish's nonterminal leaf values | Prediction gains that survive controls, then stronger prospective games |

All experimental options are disabled by default. The strict reference and
Adaptive remain independent reconstructions of Obscuro, not the authors' code
or verified reproductions of its playing strength.

### Root breadth versus depth

The two variants change only `--worlds` to 64 or 128. Their opponent requests
256 worlds. Both sides retain up to 4,096 belief states, use the same frozen
executable, and keep the normal one-second search setting.

The world target is a minimum used when filling roots, not a cap on the final
search tree. Reused subtrees and off-path roots can push the count far above it.
In the first eight completed games, candidate median actual roots were 64 and
128, but their 90th percentiles were 1,383 and 2,695. Median whole-decision time
was 1.170 and 1.178 seconds, respectively. These measurements confirm that the
knob changes construction; they do not establish deeper search or better play.

There are 48 planned games: 12 color pairs per variant, interleaved by seed.
The first eight had no forfeits, candidate fallback, or search-deadline events.
Strength results are withheld until all 48 finish. At the initial measured
rate, the full screen needs approximately 91 minutes of exclusive compute,
plus time waiting for the other experiments.

### Threat-directed expansion

`--threat-search` detects newly attacked king and escape squares, enemy sliders
behind one blocking piece, and king relocation in a dangerous region. These
signals come from sampled search hypotheses. Priorities are aggregated by
action across distinct states sharing an information set, so indistinguishable
worlds use a common exploration distribution. This uniform aggregation is not
a posterior probability estimate.

One quarter of expansion attempts may change one branch choice, balanced
between the two exploring players. This is an attempt budget, not a guarantee
of one quarter of CPU time. The remaining search, regret updates, utilities,
and final action policy retain their existing behavior. Exact terminal children
receive no priority because expanding them cannot add information. Priorities
are rebuilt after tree retention so discarded worlds lose their votes.

New metrics record priority attempts, choices, expansions, terminal discoveries,
and maximum depth reached by those expansions. The 24-game screen uses fresh
seeds 42001–42012 against frozen Adaptive.

The first completed pair confirms that the mechanism fires: all 71 solved
decisions had priority expansions. There were 36,522 designated attempts,
33,812 biased branch choices, and 31,940 successful expansions. No forfeits or
deadline events occurred. One decision fell back after belief depletion; both
sides handled one capacity event. The observed mean total decision time was
1.468 seconds for the candidate and 1.367 for its opponent, on different
positions. This does not isolate implementation overhead or establish strength.

An offline audit of the earliest completed threat-search loss (White, seed
42001) found a concrete failure at ply 75. Black moved its hidden rook a7–c7,
then White moved its king b3–c3 onto the rook's open file. On referee truth,
9 of 12 legal moves avoided immediate king exposure; Kc2, Kc3, and Kc4 did not.
There had been no fallback, depletion, capacity event, or belief reduction.
Priority expansions occurred on all 38 decisions, including 517 on the final
turn. The final search had 834 belief positions, 461 carried roots, and no fresh
roots. Whether the true board was represented remains unverified. This case
does not show that a better private-information decision was available or that
an alternative would win. Preserve the fixed candidate until the screen ends;
the next diagnostic is belief/root coverage and risk across represented worlds.
Exact replay hashes and the move sequence are in `threat-loss-case.json`.

### Learned leaf evaluation

This prototype predicts the eventual outcome of a sampled board, then blends
that prediction with the existing Stockfish score:

```text
learned_value = tanh(dot(weights, features) / 2)
leaf_value = 0.85 * stockfish_value + 0.15 * learned_value
```

It is a policy-dependent sampled-state heuristic. It has no belief or private
history input and is not a general information-set value function. At runtime,
it sees the search's hypothetical board, never a separate referee truth input.
Exact terminal values remain unchanged, and the Stockfish cache continues to
store raw Stockfish values.

Features cover Stockfish score, side to move, material, pawn advancement, king
escape squares and pressure, game stage, visibility, hidden material, and hidden
pressure around the opposing king. Color exchange plus rank reflection negates
all features; the model has no intercept. A structural review found that
`enemy_king_seen` duplicates `king_attacked` under these rules. Version 2 fixes
the duplicate coefficient at zero before fitting. Version 1 is retained as a
superseded exploratory fit, not used to select a playing candidate. The correction
was chosen before inspecting held-out test or public-replay scores.

The frozen local corpus contains 208 completed games: 136 training, 30 validation,
and 42 test games. Entire seed groups, including color pairs and experimental
twins, stay in one split. Exact duplicate trajectories are removed. Each game
has equal weight; positions are sampled every five plies starting at ply eight,
with exact terminal states excluded. Labels are final White game points.

The training table has 2,113 positions. The immutable validation table has 426;
the version 2 loader excludes one completed repetition-draw frame that a
state-only terminal check missed, leaving 425. The test table has
708 positions. A separate public distribution check uses 2,082 positions from
109 of the 110 previously collected arena games; one game ends before sampling
begins. Public games do not enter fitting or hyperparameter selection.

Controls are raw Stockfish, fitted Stockfish calibration, and a fitted model
without visibility features. Ridge strength is selected from 0.001, 0.01, and
0.1 using validation only. The blend remains fixed at 0.15. The locked version 2
fit gives the following validation log loss (lower is better):

| Evaluator | Validation log loss |
| --- | ---: |
| Raw Stockfish | 0.626167 |
| Fitted Stockfish calibration | 0.572715 |
| Nonfog board features | 0.549075 |
| Full model, duplicate feature excluded | 0.549502 |
| Full model blended 15% with Stockfish | 0.597715 |

This suggests useful calibration and ordinary board information, without
evidence of an additional visibility benefit. Held-out results determine
eligibility for prospective games. Version 1 gave essentially the same validation
ordering, but remains superseded because of the structural problems above.

A larger evaluator requires better targets before a larger model. The planned
next steps are to record actual sampled leaf contexts and reach weights; produce
continuation labels with agents retaining their private histories and uncertainty;
then compare belief-conditioned values or several continuation-policy value
heads. Giving continuation agents the sampled full board would train the wrong
information game. Whole parent games must stay in one data split, and opponent
continuation choices must remain consistent across indistinguishable states.

Before any model games, the declared gate requires:

- The blended fog model must beat raw Stockfish on local test log loss.
- Both pure and blended fog models must be within 0.01 log loss of their
  corresponding nonfog controls.
- On public games, the fog blend must be within 0.01 of raw Stockfish.
- Structural checks and a runtime comparison must pass.

This is a permissive gate for a small game experiment, not proof that fog
features help. A claim about those features additionally requires comparison
against calibration and nonfog controls, with uncertainty. Eligible models get
24 prospective games on seeds 43001–43012; failing models remain negative
results and do not advance automatically.

Version 2 passed this gate and its 24-game screen is now launched. Held-out
prediction results are:

| Evaluator | Local test: 42 games | Public check: 109 games |
| --- | ---: | ---: |
| Raw Stockfish | 0.540599 | 0.486698 |
| Fitted Stockfish calibration | 0.540320 | 0.492564 |
| Nonfog board features | 0.520756 | 0.489548 |
| Full model | 0.521169 | 0.488004 |
| Nonfog model blended 15% | 0.531115 | 0.481248 |
| Full model blended 15% | 0.531224 | 0.480912 |

The blend's local log-loss improvement over raw Stockfish is 0.009376, with
a seed-group bootstrap 95% interval of −0.002983 to 0.021115. On public games
the gain is 0.005786, with an interval of −0.001288 to 0.015489. Both intervals
include no improvement. Full versus nonfog gives no local visibility-specific
benefit. The small public difference favors visibility features, but repeated
opponents and related games limit the game-level interval's interpretation.

Only two local test games, one seed pair with 26 sampled positions, use the
normal 1-second/180+2 setting. There the blend is worse: 0.268967 versus
0.260097 for raw Stockfish. This tiny subset reinforces the need for fresh
normal-budget games; it was not used to change the locked model or gate.

Runtime checks measured approximately 0.569 microseconds of additional work
per prediction. On 10,000 repeated expansions with 322,200 child values and
mostly cached Stockfish results, runtime rose from 0.4124 to 0.5953 seconds
(44.4%). The workload had identical child counts and 201 Stockfish calls in
each run. This deliberately cache-heavy benchmark isolates evaluator cost;
it is not a measurement of total-agent slowdown.

## Selection and confirmation

Every match uses the unmodified official referee, both colors, the normal
one-second search setting, and 180 seconds plus two seconds per move. Candidate
failures count as losses; opponent forfeits are also retained and reported.
Local games lack the arena's CPU and memory sandbox.

Screens select candidates only: at least 15 points in 24 games and no candidate
forfeits. Wait for every eligible track's full screen before ranking. At most
one candidate is then locked for 100 fresh games, with seeds 44001–44050
reserved. Confirmation requires at least 60% of points and a paired 95%
confidence lower bound above 50%, with no candidate forfeits. The confirmation
interval resamples the 50 color-pair mean scores 10,000 times, using seed 7980
and the 2.5th and 97.5th percentiles. Promotion also requires replication and
opponent-style checks. Any subsequent adjustment needs new evaluation seeds.

The entire round shares `benchmarks/compute_slot.py`. Builds, feature extraction,
model fitting, runtime measurements, and timed games acquire the same advisory
lock. Separate match runners release it between color pairs. This avoids running
training or another timed game alongside a measured decision. The lock protects
only cooperating processes; unrelated machine load remains a limitation.

## Validation and limitations

The integrated implementation passed 13 official and 52 project tests. Isolated
threat-search fixtures also passed undefined-behavior checks. Eight fixed-work
private-history decisions matched the incumbent's moves, mixed strategies,
search counts, and Stockfish calls with both new features disabled. This checks
default-path behavior; it does not establish identical timed-game trajectories.

The evaluator tests cover color symmetry, range, model parsing, zero-blend
behavior, raw-cache consistency, and exact terminal preservation. Trainer tests
cover known signals, equal game weighting, and final-frame/partition filtering;
all four passed. A final native rebuild passed all 11 C++ integration tests and
produced the same executable hash as the earlier tested candidate. A separate
provenance check caught both modified and deleted model files. Live game results remain the
necessary test of playing strength.

Most historical local data came from faster searches: 176 games used a
0.15-second setting, 20 used a short two-second clock with a 0.05-second increment,
and only 12 used the normal one-second, 180+2 setup. Recorded played positions
also differ from hypothetical search leaves. Report these strata separately.
Local test games were held out from coefficient fitting, but some had already
been examined in earlier research; they are not untouched hypothesis-discovery
data. The prospective game screen is consequently essential.

## Continuation and evidence

The user approved a separate 30-minute research follow-up, then paused both it
and the daily public-player scout on October 21. The user subsequently restarted
the unfinished games after a computer shutdown, and then requested another
pause to test parallel execution. After the calibration below, the user resumed
sequential execution. All 96 screening games are now complete. No default has
been promoted.

| Candidate | Wins | Draws | Losses | Points / 24 | Advances |
| --- | ---: | ---: | ---: | ---: | --- |
| 64-world root target | 8 | 3 | 13 | 9.5 | No |
| 128-world root target | 13 | 4 | 7 | 15 | Yes |
| Hidden-threat search | 13 | 2 | 9 | 14 | No |
| Learned fog evaluator | 9 | 2 | 13 | 10 | No |

Every completed game has valid recorded provenance and no bot forfeit. The
computer-shutdown interruption and the black-only recovery are preserved
separately; the previously completed white game was retained unchanged.
The 128-world configuration is the only candidate to meet the predeclared
15-point advancement rule. Its locked 100-game confirmation run started on
October 21 at 22:07 UTC, with user approval, using fresh paired seeds
44001–44050. Games ran sequentially under the shared compute lock, with the
same frozen executable and 1-second search setting at 180+2 clocks. The 62.5% screening
point rate is exploratory selection evidence, not proof of superiority.
Confirmation still requires at least 60% points with a paired 95% interval
strictly above 50%, followed by replication and other-opponent checks.

On October 21, the user stopped this confirmation to prioritize adaptive timing.
The runner exited between completed pairs: 60/100 games (30 pairs, seeds
44001–44030), 19 wins, 9 draws and 32 losses, for 23.5/60 points (39.2%).
No games were interrupted and no forfeits occurred. This is an incomplete,
user-stopped confirmation; its descriptive score does not establish superiority
or qualify the candidate for promotion. All games and previously recorded clock
anomalies remain in the research record. The stop record is
`results/research-round-2026-10-20/root-budget-confirmation-user-stop-2026-10-21.json`.
Do not resume without an explicit user request. The adaptive-clock evaluation
continues with its original locked plan and the shared compute lock.

The requested concurrency calibration used 48 matched blocks (192 decisions),
four frozen bot configurations and two opening observation histories. Alternating
isolated/concurrent order and identical seeds controlled the comparison. Two
concurrent decisions finished about 2.00 times faster overall, but each bot
retained only 57.2% of isolated search expansions (paired block bootstrap 95%
interval 55.2–59.4%). Configuration means ranged from 56.2% to 58.2%; the
concurrent champion partner retained 57.8%. Tail response time stayed near
1.104 seconds, and no failures or fallbacks were observed. CFR iteration counts
increased, so concurrency changed the mix of search work rather than scaling
every operation uniformly.

This failed the predeclared 90% expansion-throughput gate. The conditional
full-game smoke test was therefore not launched. These are opening throughput
measurements, not strength results or proof of a particular hardware bottleneck.
The remaining strength-screen games were subsequently completed under their
original sequential conditions. Both automations remain paused. The complete
calibration, frozen hashes, raw block metrics, decision-overlap checks and plan
are preserved in
[`parallel-calibration-2026-10-21.json.gz`](../benchmarks/studies/parallel-calibration-2026-10-21.json.gz),
with a readable [result index](../benchmarks/studies/parallel-calibration-2026-10-21.json).

The local coordinator is
`results/research-round-2026-10-20/coordinator.json`. It records plans, frozen
snapshots, worker sessions, selection rules, and next steps. Read it before
launching work; do not duplicate live runners or resume incomplete color pairs
without first checking their state.

The study archive is generated by `benchmarks/package_search_value_study.py`.
It preserves plans, feature tables, fitted models, reports, source provenance,
and completed pairs while recording unfinished batches as pending. Refresh the
archive and this report as results finish. Native binaries are local build
artifacts and are represented by their hashes.

Offline fitting requires NumPy 2.3.5, pinned in `requirements-research.txt`.
The current run used the bundled Codex Python runtime; extraction used the
project virtual environment and official referee. A standalone environment can
install the optional requirements and run
`python -m unittest discover -s benchmarks -p fog_value_tests.py -v`.
The playing executable does not require NumPy or Python.

Relevant source files are `native/threat_search.hpp`, `native/fog_evaluator.hpp`,
`native/search.hpp`, and `benchmarks/fog_value_*.py`. See
[Obscuro, sections 3.3 and C.5](https://arxiv.org/html/2506.01242v2) for the
underlying search and leaf evaluation context, and
[Depth-Limited Solving for Imperfect-Information Games](https://arxiv.org/html/1805.08195)
for why a single state value is an imperfect substitute for strategically valid
continuation values.
