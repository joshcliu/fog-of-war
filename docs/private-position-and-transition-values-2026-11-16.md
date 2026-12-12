# Can a learned evaluator pick the better hidden-board plan?

The original study varied one decision at 37 positions and used ordinary search for the rest of each game. The four-board planner earned 41/74 against frozen Fogitos and 33/74 against Misty Resolve. The native moves earned 44 and 39.5. The four-board moves sometimes improved on both native and single-board proposals. A selector would have to recognize those opportunities from private observations before the opponent replies. [Original results and paired intervals](observation-planner-2026-11-15.md)

Across the 37 positions, four boards strictly outscored the native move against both defenders in five positions and strictly underperformed against both in eight. There were seven positions where the direction reversed from one defender to the other. Each defender played just two repeats per move. In the 33 positions where the two moves differed, at least one repeat tied on game points at 27 positions against Fogitos and 25 against Resolve. These retrospective counts describe how noisy a single move label is. [Points by position](../results/sketch5-observation-planner-returns-2026-11-15-v1/outcome-breakdown.json)

## Learn from alternate moves

The first models learned to rank the native move and the four-board proposal from 840 terminal branches across 143 training positions and 125 opening families. Frozen Fogitos supplied the defending policy for all training labels. New cases came from two other cohorts with disjoint openings. Of 48 registered positions, 39 supplied sufficient private search roots. Three had too few roots, four games had already ended and two lacked usable search roots. The proposals differed from the native move in 33 cases. A baseline using static features retained every native move. The model using board-set features and the model adding private history each changed one move, at different positions. Advancement required at least four changes. This leaves their playing strength unresolved. [Protocol](../benchmarks/plans/local-private-set-ranker-2026-11-16-v1.json) · [Fits and sealed choices](../results/local-private-set-ranker-2026-11-16-v1/fit-review.json)

## Learn from entire games

The next models trained on every eligible decision after ply seven in strong search-bot games. Training included 62,338 decisions from 737 games. Validation included 8,003 decisions from 91 games in two reserved cohorts. Game seeds, opening families and transcripts were disjoint across the split. Game outcomes and referee information were used to evaluate decisions. The policies received the actor’s private view, and the memory model also received its private history. The simpler material baseline used the actor’s pieces, visible enemy material, enemy king visibility, total visibility, side and game phase. [Corpus and qualification rules](../benchmarks/plans/local-spatial-continuation-design-2026-11-16-v1.json)

The mean squared error predicting final game points was 0.16784 with material, 0.20244 with the current-view neural network, and 0.20145 with the network including private memory. Lower is better. The paired 95% interval for memory minus current was −0.0116 to +0.0099. A CPU audit rebuilt all 8,003 validation observations and 2,527 simulated nonterminal observations independently, and reproduced the four GPU checkpoints’ ensemble forecasts within 0.000001. [Forecasts](../results/sketch5-spatial-continuation-value-2026-11-16-v1/result.json) · [Independent replay](../results/sketch5-spatial-continuation-value-2026-11-16-v1/independent-replay.json)

Using each model to select among archived moves yielded these retrospective terminal scores. Each position contributes the average of its two repeats, so the scale is 37 points per defender. The underlying games are the original 376 continuations.

| Choice | Frozen Fogitos | Misty Resolve |
|---|---:|---:|
| Native move | 22 | 19.75 |
| Material at simulated leaves | 19.25 | 16.5 |
| Current-view network at simulated leaves | 18.25 | 16.75 |
| Private-memory network at simulated leaves | 17.5 | 16 |

## Learn what a candidate move changes

The last model takes a private history and a proposed move and estimates how the material-and-visibility forecast will change by the player’s next decision. The target comes from the actor's real next observation or final points for a game ending before then. The network also predicts observed changes in piece counts and visibility. The paired control learns the final game result from exactly the same actions and inputs. Training used the same corpus and two shared initialization seeds per objective, ten epochs each. Decisions require no referee state or sampled board. [Registered comparison](../benchmarks/plans/sketch5-private-transition-values-2026-11-16-v1.json)

On the 91 reserved games, predicting the change reduced mean squared error from 0.00645 (predicting no change) to 0.00605, improving on both validation cohorts. The terminal-target control had error 0.03188 for this task. The change predictor earned 19.25/37 retrospectively against Fogitos and 19.75/37 against Resolve. It therefore missed the move-ranking requirement despite passing its forecast check. All four fits completed on one Sketch5 RTX 6000 Ada. They produced research checkpoints and did not qualify for prospective strength games. [GPU results](../results/sketch5-private-transition-values-2026-11-16-v1/result.json) · [Checkpoint hashes](../results/sketch5-private-transition-values-2026-11-16-v1/models.json)

An independent CPU replay reconstructed all 94 candidate inputs and 8,003 validation turns. All three selectors chose the same actions as on Sketch5 at all 37 origins. The largest individual CPU/GPU forecast difference was 0.00030, above the audit’s 0.00002 numerical tolerance. Cohort errors agreed within 0.000001. The decision scores reproduce across both implementations. [CPU replay results](../results/sketch5-private-transition-values-2026-11-16-v1/independent-replay.json)

## Architectural implication

Use the current solver and a multi-board search to generate competing actions. Train the choice on **differences in game points between actions from the same private history**. Generate these labels by branching both moves, varying the defender and repeating each move. The evidence motivates collecting many more distinct situations with several defending styles. The first ranker had 143 positions against one defending policy. Whole-game supervision covered more positions but recorded just the move that was actually played at each one. A useful first test is whether a learned preference transfers to an unseen opponent on fresh openings when both moves are available. Report success only after a prospective comparison with native play. All three learned selectors remain experimental.
