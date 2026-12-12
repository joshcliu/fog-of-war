# Learning the opponent's replies and our own continuation value

A search player trained on frozen Fogitos self-play predicted native moves and final game points better on held-out games. It then enumerated 205,442 legal replies across 76 private decisions. The learned reply probabilities changed none of its first choices compared with the public reply model using the same value function. The blocker in these examples is translating possible responses into an ordering of *our* alternatives. [Search protocol](../benchmarks/plans/native-response-expectation-2026-11-16-v1.json) · [Portable model and search](../research/native_response_search.py)

## Training and playing interface

Of the original 288 training-designated self-play games, 101 shared their eight-ply opening with one of the retrospective comparison positions. Another 59 repeated an opening already included. We kept one game from each remaining family and allocated 89 to fitting, 19 to validation and 20 to test. Each game contributes equal total training weight. The reply policy takes an opponent's current private view and legal move menu. It adjusts an existing policy's probabilities using move geometry and visible tactical relations. The separate value function processes our own sequence of views, including fresh and older sightings, and estimates final points under native follow-through. Draws count as half a point. Source game outcomes are observational targets. [Opening families](../results/local-native-response-expectation-2026-11-16-v1/families.json) · [Frozen weights and held-out results](../results/local-native-response-expectation-2026-11-16-v1/offline.json)

| Prediction on 1,897 decisions in 20 held-out games | Baseline | Trained |
|---|---:|---:|
| Opponent move log loss (lower is better) | 2.659 | 2.617 |
| Game-points squared error (lower is better) | 0.2125 | 0.1920 |

Both improvements also held on validation. The value baseline predicts from game phase alone. Search pushes each proposed first move on every retained compatible board, passes the opponent its own view, then considers every legal response. The value calculation receives just our resulting private history. Weights sum across replies and equally across distinct sampled positions. Exact king-capture/draw outcomes take precedence within a simulated branch. Repetition history for a sampled board starts at that root. Median local calculation time for the restricted archived menu was 0.28 and 0.30 seconds across the two panels. These timings exclude belief maintenance and do not measure a full arena turn.

## Did the moves earn more points?

There were 376 played continuations from the first 37 positions and 752 from 39 other positions. The same complete native policy resumed after each initial choice. All candidate choices were sealed before matching scores. These terminal games had been studied before, so the comparison is retrospective. The 76 decisions were selected with at least eight retained boards. Exhaustion requires separate evidence. [Branch scores](../results/local-native-response-expectation-2026-11-16-v1/review.json) · [Information audit](../results/local-native-response-information-audit-2026-11-16-v1/review.json)

| How we choose the initial move | 37 vs Fogitos, /74 | 37 vs Resolve, /74 | 39 vs Fogitos, /156 | 39 vs Resolve, /156 |
|---|---:|---:|---:|---:|
| Native search | **44** | **39.5** | **87.5** | 79 |
| Native imitation, directly | 41.5 | 36.5 | 87 | 77.5 |
| One fitted reply per world + learned value | 39 | 33 | 74 | 75 |
| Every fitted reply + learned value | 39 | 33 | 78 | 79.5 |
| Actual board + every modeled reply (diagnostic) | 39.5 | 35.5 | 75 | 79.5 |
| Actual replies from other repeats + learned value (diagnostic) | 41 | 35.5 | 76.5 | 80.5 |

On the 39-position panel the native replies that actually occurred had support on at least one retained board in 364/372 continuations per defender. The mean probability assigned to the realized reply improved from 7.74% to 8.61% against Fogitos and 7.78% to 8.66% against Resolve, counting zero for missing support. Enumerating every reply improved on sampling one by four points and 4.5 points respectively. Both public-prior and native-fitted exact integrations chose the same move throughout these two panels. The model changed 29/39 choices relative to native search. Giving it actual opponent replies from different repeats at the same private position still cost 11/156 points against Fogitos, paired 95% interval −14.3 to −0.7 percentage points. The value function can predict game difficulty and still misprice the difference between moves. Play against a different defender, a larger library of continuations, and a different belief distribution could yield a different ordering.

In 114190007, the rook-on-d8 example, the full sampled belief assigned only 0.63% probability to ...Rxd1 after f6 using the fitted policy (public prior 0.82%). Both actual defenders made that capture in all eight scored pawn continuations. On the true starting board this new planner selected the bishop retreat Bf3. Scoring actual successor views also preferred Bf3, estimated at 0.583 points versus 0.496 for f6. Thus the missing risk is recoverable in this position. Other decisions behave differently. In 114250010, the model's e3–d2 earned 4/4 against each defender and outscored the native choice e5–d7, worth 2/4 and 3/4. [Rook case](../results/local-native-response-expectation-2026-11-16-v1/fresh/risk-114190007-1.json) · [Matched continuations and other-replicate predictions](../results/local-native-response-information-audit-2026-11-16-v1/fresh.json)

## Training for the difference between two choices

A separate registered candidate learned directly from terminal outcomes after competing moves. We used 984 archived interventions from six earlier study sources considered for training, organized into 492 action pairs in 78 positions and 60 opening families. Whole matching openings were removed from training. Each pair shared the exact starting position, defender and repeat. We used private successor features and incorporated an immediate terminal result exactly. Controls learned from absolute final points on the same branches or used the unadapted self-play critic. Weights, reply probabilities and search were frozen before each evaluation. [Paired training protocol](../benchmarks/plans/paired-continuation-critic-2026-11-16-v1.json) · [Fitting data and checkpoint hashes](../results/local-paired-continuation-critic-2026-11-16-v1/fit.json)

| Critic in the same search | 37 vs Fogitos | 37 vs Resolve | 39 vs Fogitos | 39 vs Resolve |
|---|---:|---:|---:|---:|
| Original self-play critic | 39 | 33 | **78** | **79.5** |
| Absolute branch outcomes | 40 | 33.5 | 69 | 72.5 |
| Paired branch differences | **40.5** | **34.5** | 75.5 | 76.5 |

The paired fit outscored the absolute-outcome control in every cell but underperformed the original critic against both opponents on the larger panel. Neither planner earned advancement to fresh whole games. There were 60 independent training openings behind the 984 branches. A next experiment should spend simulations on independent private histories and complete, observation-dependent policies that can follow through on the decisions they propose. [Results and frozen choices](../results/local-paired-continuation-critic-2026-11-16-v1/review.json)
