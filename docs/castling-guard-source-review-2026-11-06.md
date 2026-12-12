# Castling eligibility in the optional guards

This is a source review and postgame inventory, not a tested repair or a new
strength result. Neither running candidate changed.

The frozen engine's `_commit_material_check` and `_catastrophe_prune` skip a
sampled board when the proposed move is absent from both `board.pseudo_legal_moves`
and `board.legal_moves`. For most moves, the pseudo-legal test permits the
king exposure relevant to Fog of War. Castling is an exception: the inspected
python-chess generator checks attacks on the king's origin, transit and destination
even in its pseudo-legal generator.

The same engine's `ChessRules.pseudo_legal_moves` explicitly adds structurally
available castles through attacked squares. The course referee likewise omits
those attack restrictions. The optional guards bypass that rule interface.
Consequently, their castling risk can be conditioned on a subset of boards that
already passes ordinary chess's attack test. If no sampled board passes, the
guards instead return their conservative empty-sample risk. These are different
failure modes; accepting every castle without checking rights and blockers would
be an incorrect repair.

The separate native king scan uses `gen_fow_pseudo_legal_moves`, so it does not
share this particular filter. Its final override still depends on a completed
scan and an eligible, value-comparable zero-risk alternative. That protection
does not make the optional guards' eligibility definition consistent.

## Prevalence in the completed Linux screen

The inventory covers all 24 independently reviewed catastrophe-shortcut screen
games, both players, without selecting outcomes. It reads saved actions, private
observations and king-risk tables; it executes no rules, attacks or new decisions.

| Recorded item | Candidate | Parent |
| --- | ---: | ---: |
| Decisions | 1,189 | 1,194 |
| Decisions mentioning an available, guarded or played castle | 76 | 46 |
| Published castles | 22 | 20 |
| Castling options with positive independent sampled king risk | 5 | 0 |
| Published castles with positive recorded risk | 0 | 0 |

All five positive-risk alternatives came from the candidate's **win** in
71470106 White, at private endpoints 16, 18, 20, 22 and 24. Kingside castling
had 36, 30, 27, 28 and 26 risky boards respectively in the independent
1,000-board samples. The published moves were c2c3, h3h4, h4h5, h5g6 and h1h8.
None of these records proves that an optional guard inspected or excluded the
same boards: its sample is different and unavailable.

This is therefore not an established explanation for the six losses in that
screen. It warrants a bounded rule-consistency test, without displacing the
current native-exchange evaluation or claiming that a castling repair would
improve strength. A future test should cover safe castles, attacked transit,
attacked destination, missing rights, blocked paths and both colors, then compare
full guard decisions on identical private inputs. Only a separately validated
candidate could enter fresh games.

## Evidence

- Inventory source: `benchmarks/misty_catastrophe_shortcircuit/castling_inventory.py`.
- Immutable output and input hashes:
  `results/sketch5-catastrophe-shortcircuit-2026-11-06-v1/castling-guard-inventory-2026-11-06.json`.
- Inspected guard source: frozen `engine_v2.py`, lines 745 and 901; source hash
  `d1fc263384ea996d0290ae8ec610562439c0a6eb817a812bf60bdbe3d75068b7`.
- Inspected Fog rule interface: frozen `rules.py`, lines 262–300.
- Inspected python-chess: installed `chess/__init__.py`, lines 1819–1834 and
  3735–3767. This local source inspection is not a new Linux runtime parity test.
- Independent scan: frozen `fow_rust/src/king_risk.rs`; referee:
  `vendor/mit-starter/referee.py`, lines 77–106.

The table counts logged opportunities and mentions, not incorrect decisions,
causal saves or calibrated probabilities. The native exchange port deliberately
preserves the parent guards' eligibility policy.
