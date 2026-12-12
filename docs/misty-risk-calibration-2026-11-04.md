# What the recorded danger estimates predict

This read-only study covers every normal-clock game in the completed early-scan,
shield and captor cohort: 72 games, both players, 6,821 decisions. There were
6,684 complete private risk tables; the excluded decisions were 132 emergencies
and five book moves. The preceding terminal audit covered all games. This new
analysis passed both stages under the local compute lock with 2,018 pinned
inputs and peak process-tree RSS of 223 MB. It started no bots or games.

Private observations, recorded counts/values and a fixed retrospective move rule
were sealed before opening the full-board labels. Labels were computed only
afterward by reconstructing each complete game, checking board/private-observation
consistency and evaluating immediate king exposure after each privately legal
action. Every actual selected exposure matched a terminal king-capturable loss.
There is no model fit or change to a playing bot.

- [Protocol](../benchmarks/plans/macos-misty-risk-calibration-review-2026-11-04-v1.json)
- [Results](../results/macos-misty-risk-calibration-review-2026-11-04-v1/audit.json)
- [Sealed private tables](../results/macos-misty-risk-calibration-review-2026-11-04-v1/private-tables.json)
- [Postgame labels](../results/macos-misty-risk-calibration-review-2026-11-04-v1/postgame-labels.json)

## The signal is useful, but not a calibrated posterior

Of 6,177 chosen moves assigned zero danger by the independent sample, three
lost immediately. Of the 52 terminal losses with a completed search/guard
table, 49 already had nonzero sampled danger. Emergency endings are excluded
from those counts and retained separately. All three zero-estimate losses had
unfinished, truncated beliefs and omitted the actual placement from the saved
search roots. This does not establish its absence from the main belief or from
the separate guard sample, whose boards were not logged.

The all-action frequencies also distinguish danger:

| Recorded danger bin | Candidate mean estimate | Candidate actual exposure | Parent mean estimate | Parent actual exposure |
| --- | ---: | ---: | ---: | ---: |
| Exactly zero | 0% | 0.0066% | 0% | 0.0011% |
| 0–1% | 0.50% | 0.88% | 0.45% | 0.19% |
| 1–5% | 2.79% | 2.68% | 2.79% | 2.63% |
| 5–20% | 10.83% | 14.43% | 10.72% | 12.83% |
| 20–50% | 30.09% | 31.73% | 30.47% | 33.35% |
| 50–100% | 95.64% | 96.42% | 94.99% | 94.42% |

These are descriptive counts of hypothetical actions in visited states, not
independent trials. Actions share positions, positions share games, policies
determine which states are visited, and termination censors later states.
No confidence interval, general calibration guarantee or candidate-versus-parent
strength inference follows. The counts do not justify discarding the existing
signal as meaningless, nor interpreting a zero sample count as certainty.

## A blanket minimum-risk selector is not established as an upgrade

Before labeling, the comparison rule was fixed: choose the lowest sampled
danger, break ties by highest recorded value, then lexicographic UCI. It was
evaluated for one move at each recorded position only, without continuing the
counterfactual game. It changed 2,674 choices, including equal-risk tie changes.

| Retrospective outcome | Experimental candidates | Frozen Idle Budget parent |
| --- | ---: | ---: |
| Existing immediate exposure avoided | 8 | 5 |
| New immediate exposure introduced | 2 | 3 |
| Actual chosen exposures | 29 | 23 |
| Exposed positions with an actual safe alternative | 24 | 15 |
| Exposed positions with any sampled zero-risk alternative | 3 | 1 |

Thirteen immediate exposures would be avoided and five introduced. Avoiding a
capture does not establish a win, and the comparison omits later material,
information and positioning consequences of thousands of altered moves.
Thirteen of the 52 exposed endings had no actual immediately safe legal action;
those positions require earlier improvements. In 48 of 52 exposed endings,
every action had some sampled danger, so widening a zero-risk override alone
has limited reach in this cohort.

One useful counterexample is shield 1853201 White at ply 100. With no enemy
pieces visible, the actual `h1g2` had sampled risk 125/1,000 and value -0.897.
The risk-only rule chose `c5c6`, risk 28/1,000 and value -0.869. Postgame truth
shows `h1g2` was the only immediate escape; the apparently safer pawn move loses.
Two plies later, `g2h1` had risk 0/1,000 and lost, with 169,146 current boards
and unfinished truncated enumeration. That is a sequence of uncertain
distributions, not an unperformed king scan. It cannot be repaired by treating
the smaller sample fraction as ground truth.

## Consequence for the research queue

Keep the running timing experiment unchanged. This analysis does not admit a
new guard, tune its value band, or transfer hypothetical escapes into points.
It supports retaining the measured danger signal while testing earlier search
decisions and belief representation separately. The already prepared larger/
deeper-search composition remains a concrete next test after timing and its
own Linux safety gates; it has not shown stronger play. Any future weighting
or risk-selection change needs a fresh protocol and real continuation/game
validation, not selection from these historical endings.

## Follow-up partition after the first larger-search loss

A read-only, post-hoc partition of the same saved tables separates changes made
only to break equal-risk ties from changes that strictly lower the estimate.
It neither creates a new holdout nor changes the original comparator.

| Private-table condition | Tables | Changed choices | Strict risk decreases | Exposures avoided / introduced |
| --- | ---: | ---: | ---: | ---: |
| Chosen move has zero risk | 6,177 | 2,479 | 0 | 0 / 0 |
| Every action has positive risk | 479 | 167 | 85 | 12 / 5 |
| Chosen move has positive risk and a zero-risk alternative exists | 28 | 28 | 28 | 1 / 0 |

Within the all-positive group, the 85 strict decreases account for 11 avoided
exposures and four introduced exposures. The other 82 changes merely choose
among equal minimum-risk actions; they account for one avoided and one introduced
exposure. Thus most of the blanket selector's 2,674 changes were unrelated to
lowering king risk. A possible future intervention should distinguish those
cases rather than infer that thousands of move changes are necessary.

This is descriptive development evidence, not validation of a new restricted
policy. The same calibration and trajectory limitations still apply. No rule,
threshold, candidate, or live cohort changed as a result of this partition.
[Saved grouping and original input hashes](../results/misty-capacity-early-review-2026-11-04-v1/historical-no-zero-risk-strata.json).
