# Value a second visit inside the RC13 search tree

A new search board has no earlier repetition trail. A carried branch can remember one. Stock RC13 recognizes a third visit as a terminal draw. When a leaf returns for the second time to the same position, Stockfish still gives it the ordinary board value.

Across the 200 retrievable RC13-settings games against v10, 104 of 393 nonterminal four-ply returns were followed by a threefold draw within four more plies (26.46%). Other eligible positions drew within that window 1.88% of the time. Matching the same game and ten-ply stage reduced the difference to 13.27 percentage points (seed-paired 95% interval +7.66 to +19.06). The independent RC12 panel against v10 yielded 123/455 (27.03%) and a matched difference of 13.36 points (+7.69 to +19.21). The matched RC12–v9 difference was 10.52 points (+3.71 to +19.24). Multiple positions from one game can precede the same draw.

The challenger reduces a nonterminal leaf's signed value toward a draw by the frozen 26.46% estimate when that hypothetical board matches its fourth ancestor under the course repetition rules. The same adjustment makes a repeating winning line less attractive and a repeating losing line more attractive. The actual referee board supplies only offline labels. This does not tell a player which hidden world is real, and the empirical hazard from played games might not apply inside search.

The registered Linux study first checks both expansion paths, fixtures, default-off parity and how often the feature fires in live play. Eight short games must register at least 16 priced leaves across at least two games before the four 24-game strength cells open. In those cells both the challenger and stock RC13 face submitted v10 and v9 with matched seed pairs and colors.

[Protocol](protocol.json) · [Measured hazard and matched intervals](../../../../results/arena-route/rc13-second-visit-20261130-v1/decision.json) · [Frozen diagnostic and match inputs](../../../../results/arena-route/rc13-second-visit-20261130-v1/inputs.tgz)

### Final field result

All 96 full-clock games finished with clean outcomes. Against v10, pricing the second visit scored 13/24 with 10 wins, 6 draws and 8 losses. Stock also scored 13/24, with 11 wins, 4 draws and 9 losses. The paired 95% interval for the difference in points per game was −20.8 to +16.7 percentage points. Against v9 both scored 13.5/24, with 12 wins for the challenger and 11 for stock. The corresponding interval was −27.1 to +27.1 points. The change reached all 48 challenger games. It priced 409,471 leaves against v10 and 245,455 against v9. It failed the strength gate.

The two v10 matchups had four seed-and-seat combinations that flipped between an outright win and a loss, two in each direction. Three stock wins became draws and two stock draws became wins. These are outcomes of paired complete games with potentially different trajectories. [Paired replay audit](../../../../results/arena-route/rc13-second-visit-20261130-v1/field-phase-audit.json) · [Frozen Linux field records and replays](../../../../results/arena-route/rc13-second-visit-20261130-v1/terminal-field-replays.tgz)

### Can four moves predict a draw before the board returns?

We trained a second model on 671 public games with usable positions, holding Fogitos and Greek Gift out of training. Its baseline knows material, move number and the reversible-move clock. The extra inputs describe which pieces have just retraced their steps. Each example comes from a position that differs from all four preceding positions. The target is an official threefold draw within eight more plies.

On 3,019 positions from 123 RC13-settings games against v10 with unseen openings, 143 positions preceded a draw in that window. Their forecasts improved from 0.0413254 to 0.0392614 Brier loss. The relative reduction was 4.9947%, just below the registered 5% cutoff. The absolute gain had a seed-paired 95% interval of +0.00055 to +0.00381. Five to eight plies before the draw, the improvement was smaller and its interval included zero. Relative Brier loss fell by 8.94% against v9 and 7.18% against v8. These are forecast results on recorded play. The predictive model failed its game admission gate. The independently registered exact-second-visit challenger remains in its field test. [Protocol](early-cycle-protocol.json) · [Training and grading](early_cycle.py) · [Frozen fits, counts and scores](../../../../results/arena-route/rc13-second-visit-20261130-v1/early-cycle-decision.json)
