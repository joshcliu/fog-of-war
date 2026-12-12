# Predicting wins and draws from RC13's private move choices

In 48 of the 51 archived RC13-configuration repetition draws against submitted v10 the final material difference was at most two points. Across all 51, the median ending still had eight pawns and three pieces besides the kings and pawns. A legal way to keep playing existed in every game. Whether Fogitos can identify an alternative with better winning chances while the board is hidden is the practical question. [Original draw audit](../../../../results/arena-route/rc13-reply-hazard-20261129/draw-conversion.json)

We trained two three-outcome predictors on 687 eligible top-20 public games, including 56 draws. Both see the mover's private position, previously captured material, visibility and recent history. One also sees the proposed action, such as a capture, a king move or a reversal. Each public game gets equal total training weight. We held out Greek Gift completely, other team matchups by hash, and all Fogitos games. All reported evaluation games have an eight-ply opening sequence absent from training. At inference the model can score a proposed move directly from the current private information, before receiving an observation in response. [Preregistered design](protocol.json) · [Implementation](study.py)

| Evaluation cohort | Eligible games | Position-only log loss | Position and action log loss |
| --- | ---: | ---: | ---: |
| RC13 settings against submitted v10 | 125 | 0.9714 | 0.9600 |
| RC13 settings against submitted v9 | 60 | 0.9612 | 0.9416 |
| RC13 settings against submitted v8 | 74 | 0.8577 | 0.8392 |
| RC12 against submitted v10 | 128 | 1.2019 | 1.1797 |
| Other held-out top-20 matchups | 83 | 0.6600 | 0.6508 |
| Held-out Greek Gift matchups | 62 | 0.6979 | 0.6921 |

Lower log loss means more accurate outcome probabilities. Against v10 the relative improvement was 1.18%, with a paired 95% interval of 0.0029–0.0204 in absolute log-loss improvement. Both the win and draw Brier scores improved. Of the 200 v10 archive games, 74 shared a training opening and one ended before the first measured decision. Greek Gift improved on average, with an interval spanning zero. The grade applies to moves that the players actually chose. A capture associated with winning could simply be available because a player is already winning. [Full results, exclusions and frozen coefficients](../../../../results/arena-route/rc13-outcome-choice-20261130-v1/decision.json)

The causal test starts 60 fresh games against v10 and 60 against v9. On the first qualifying decision, it takes two copies of both bots to terminal. One plays RC13's ordinary move. The other plays a legal alternative that RC13's own search valued within 0.04 of the played move, with at most one percentage point of additional immediate king risk. The frozen model must rate that alternative at least three percentage points higher in win probability and one point higher in expected score per 100 games. The supervisor charges the time spent scoring the choices. We measure wins gained, wins given back, net points and uncertainty across paired colors. The castling-repaired parent, the opponents and the checkpoint in the arena remain independent of the experiment. [Fork protocol and decision rule](forks/protocol.json)
