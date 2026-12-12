# Promotion accounting: source finding, not a tested improvement

The full Linux catastrophe-shortcut screen contains 14 promotion-input guard
records across nine decisions and six games. All six games were wins or draws.
This is not an explanation of the screen's six losses, and no source change or
new game has followed from the inspection.

Both `_commit_material_check` and `_catastrophe_prune` measure a possible
opponent capture on the board after our move, then subtract the value of a piece
our move captured. Neither adds credit for promotion. For example, if a pawn
promotes to a queen and the opponent immediately captures it, our material has
fallen by one pawn relative to before our move. The current expression can charge
the entire 900-centipawn promoted queen instead. This suggests an accounting
omission if the intended quantity is net material lost over the two moves.
It remains necessary to test the complete guard, including recaptures, promotions
that capture, alternative opponent captures, and king-danger priority. Crediting
promotion is not permission to ignore a king loss or to assume a promoted piece
survives.

Observed examples:

| Game / private endpoint | Material guard or catastrophe output | Published action | Limit of interpretation |
| --- | --- | --- | --- |
| 71470103 Black / 97 | `c2c1q` → `c6f6` | `c6f6` | Promotion had 12/613 immediate king-risk counts in the independent scan; king safety may explain this redirect |
| 71470103 Black / 99 | `c2c1b` → `a5a4` | `a5a4` | Independent king scan showed zero danger for both, but the guard used a separate sample |
| 71470103 Black / 103 | `c2c1q` → `c2c1r` | `c2c1q` | A later queen-promotion normalization replaced the guarded underpromotion |
| 71470107 White / 82 | `d7d8q` → `e1f2` | `e1f2` | Both have zero danger over the complete 322-board independent king scan; material accounting merits a controlled comparison |
| 71470107 White / 84 | `d7d8q` → `d7d8r` | `d7d8q` | Again, final promotion normalization explains the difference |

The later normalization is explicit in `EngineV2.choose_move`: after the
catastrophe guard it calls `rules.normalize_committed_move`. A guard-output
mismatch alone is therefore not an unexplained publication failure. Likewise,
counting all 91 guard redirects in this screen as successful defensive saves
would be unjustified.

Raw records and source hashes:
`results/sketch5-catastrophe-shortcircuit-2026-11-06-v1/promotion-accounting-inspection-2026-11-06.json`.
The native exchange diagnostic remains the sole newly registered hypothesis.
It intentionally preserves current exchange semantics and does not fix this
separate issue. Any promotion-accounting change needs its own protocol and
functional/private-history evidence before a strength test.
