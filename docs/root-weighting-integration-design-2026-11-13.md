# Conditional integration design for learned root weights

This is a source review and implementation outline, not a registered playing
experiment or an integrated bot. The fresh prediction qualification must close,
pass its unchanged two-model gate and pass the independent archive audit first.
No source in the running study or selected submission was changed for this note.

## Actual release interface

The selected package builds profile v1.6, with only its opening-only Resolve
limit changed to all-game Resolve. That profile inherits iterative Resolve,
nonuniform-alpha support and a CarryoverBlueprint, but disables both structural
and subtree carryover. Therefore its carried reach map is not populated and
`_nonuniform_resolve_alpha` returns the uniform default. This is the place a
new explicit prior could affect the solve without resampling roots.

The blueprint baseline is a separate input. Do not describe it simply as a
constant stub: the inherited profile enables C.1 fallback. In the packaged
`CarryoverBlueprint.opp_cfv`, absent carried values use Stockfish's opponent
value, floored by the negative previous root value when available. This source
path is not a new measurement of blueprint calibration or a safety proof.
Changing its values along with root weights would confound the experiment.

`solve_multiroot_rust_tree` builds one gadget alternative per root board and
passes weights alpha times the gadget's follow probability into equilibrium
updates. The ordinary iterative readout reads the resulting root strategy;
it does not run a second read-only gadget unless the separate commit option is
enabled. An explicit prior must also reach that optional path, without changing
whether it is enabled or altering the existing gift, follow or exit semantics.

The native root constructor starts observation histories at zero, augmented by
each player's private castling rights. It does not reconstruct an opponent's
entire hidden private history. Root boards and the paper's opponent information
sets must not be treated as interchangeable by assertion. Preserve this existing
approximation for the isolated experiment and qualify behavior in the actual
finite sampled game; do not claim the paper's full-game safety guarantee.

Reviewed source, inside the frozen composition package:

- `correctness/source/src/fow_chess/engine_profile.py`: profile inheritance and
  environment setup.
- `correctness/source/src/fow_chess/engine_v2.py`: blueprint construction,
  conditional carry feed, native solve and previous-value update.
- `correctness/source/src/fow_chess/cfr/gt_cfr.py`: alpha helper, iterative gadget
  construction and bounded readout.
- `correctness/source/src/fow_chess/cfr/blueprint.py`: absent-value/reach behavior.
- `sources/misty/fow_rust/src/lib.rs`: `add_root_from_fen` and private root keys.

## Minimal isolated change after qualification

Use the already specified lower raw-model seed, 2101132001, rather than picking
the better seed after looking at results. Add an explicit optional ResolvePrior
argument to a separate generated source copy. Do not spoof `blueprint.reach`.
Bind its mass to the exact full-FEN root order and the current private-history
digest using `research/resolve_prior.py`. Preserve all roots and their rights.

Maintain the model's recurrent private observation stream from the wire inputs
and recorded own moves. Feed the same intermediate observations used by the
qualified exporter. No opponent moves, referee board, outcome or future input
may enter the online path. Encoder progress must be transactional and resumable;
an incomplete endpoint must never supply weights for a current search.

Score only distinct enemy placements, divide their learned mass among the
represented full-state variants, and keep the frozen half-uniform mixture.
Account for encoding and scoring inside the existing turn deadline. If scoring
cannot finish, retain the original prior and log the reason. Publish no partial
weights, remove no refused root and do not fabricate a replacement world.
The concrete scoring allowance and fresh seeds belong in the later protocol.

Keep three comparisons distinct: original uniform roots, structure-only mass
over placements split among variants, and learned placement mass with the same
split. Uniform mode must reproduce the original fixed-work solver; default-off
must avoid model loading and preserve the original source path. No unrelated
guard, time, breadth, leaf or belief-recovery change belongs in this experiment.

## Required evidence before a release decision

First qualify exact uniform/default-off parity, both player orientations,
duplicate placements, full-FEN ordering, private endpoint binding and interrupted
history/scoring. Check the real native weighted equilibrium path on small games
with independently solved outcomes, including grouped information sets and the
existing optional readout. Then replay private histories with unchanged recorded
own moves to verify online/export parity and deadlines. Changed choices in this
replay are diagnostic; they do not constitute played game outcomes.

Only a separately registered safety and balanced-color playing study can show
whether the prediction signal helps. Compare against the frozen release and
the structure-only control; use the historical opponent population afterward.
Record skipped priors, likelihood concentration, effective follow mass, root
coverage, completed search work, clocks, guard redirects and failures. Weighting
may concentrate on a wrong retained world, and cannot recover missing support.
Keep the existing submission untouched until playing evidence justifies a
new checkpoint and the user authorizes submission.
