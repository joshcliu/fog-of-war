# Joint-belief value diagnostic V2: development reuse and fresh holdouts

The prepared [V1 model design](belief-value-model-protocol-2026-11-12-v1.md) was
never registered, trained or evaluated because its384game source collection
failed a logging-time gate. Preserve that design and its failed prerequisite.
This is a new data protocol, fixed before generating its validation/test games
or fitting any of its eight models. The architecture question is unchanged.

## Explicit data roles

Use all335completed parents from `sketch5-belief-value-corpus-2026-11-12-v2`
as **training/development only**, including the five games with logging stalls.
The independent failed-study review checked all rules, private records, clock
charges and hashes, with zero forfeits/censored games. It did not pass the50ms
logging gate. These are valid observations/outcomes of the recorded instrumented
policy, not evidence that instrumentation was free. Retain every attempted game;
do not exclude the five slow cases or resume the49unattempted ones. All original
train/validation/test tags in this failed cohort become development-only here.

Use a separate144game buffered-logging collection exclusively for new validation
and test. Require the successful V2 buffering/shutdown qualification and then
complete all144games with the original timing/integrity gates. There are24new
balanced-color families against each of v5, frozen Adaptive and frozen auxiliary
recovery: twelve families per opponent assigned validation and twelve test by
fixed shuffle93400001. Parent seeds93300001–93300024(v5),93301001–93301024
(Adaptive),93302001–93302024(auxiliary); other actor+1million.

The immutable inventory joins the two source cohorts, retaining source IDs,
logging modes, failure annotations and original splits as metadata. No failure
annotation or instrumentation-time feature enters a model. Both logged v5 sides
in self-play and the v5 side versus native opponents are included. Preserve the
recorded input clock, since logging delay can affect later clocks. Different
logging modes introduce a small domain shift; report it rather than claiming
an unchanged collection environment.

Apply the same outcome-blind family/trajectory/first24physical-move unions across
**both** cohorts. Cross-split groups move entirely to training. Require at least
80training,24validation and24test independent eligible groups afterward. No
replacement games if grouping or censoring makes the data gate fail. Freeze all
consumed files and both independent reviews before training. Public arena games,
smokes, V1corpus games and historical model holdouts remain excluded.

## Unchanged comparison and fresh seeds

Retain V1's four arms (calibration, private history, marginal boards, joint boards),
identical private input boundary, plies4–200, grouped weights, architecture,
40epochs, optimizer settings, early validation-checkpoint selection and one-time
test evaluation. Use fresh fit seeds93510001/93510002, bootstrap93520001 and
contract93530001. No changes based on prediction scores; none have been produced.

Retain every V1 gate: joint must beat all three controls by at least5%relative
family Brier in both seeds with paired95%lower improvement>0, no subgroup
regression>.02, and end-to-end CPU p95<=50ms. Retain independent export/prediction
audits,320checkpoint hashes, CPU/GPU resource ceilings and stop rules. The
existing model/feature code remains unchanged unless remote qualification exposes
an implementation defect, in which case preserve the failed attempt separately.

This evaluates reached-root outcomes under recorded policies, not minimax or
counterfactual leaf values. A pass still requires separately qualified branch
targets and playing tests before integration. No automatic deployment or arena
upload follows. V2 does not reclassify the original logging failure as a pass.
