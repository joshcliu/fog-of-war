# Opening split, before outcome scoring

The original connected-component split joined 1,552 of the 1,600 development games into a single component. It assigned 1,584 games to training and only two to validation. This count was checked from the eight opening moves and pair identifiers before fitting a model or inspecting the outcomes.

Use a fixed eight-ply opening hash modulo ten. Buckets 0–3 are validation and 4–9 are training. Keep a two-color development pair only when both games belong to the same split. Discard split-crossing pairs in their entirety. This keeps openings and seed pairs disjoint and avoids a giant component. Require at least 200 training games, 50 validation games and ten losses on validation. RC7 remains untouched for grading, with its opening sequences absent from training reported separately. All other feature, fitting and decision rules remain as registered.
