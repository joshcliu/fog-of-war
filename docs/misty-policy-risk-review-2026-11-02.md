# Risk choices across the completed allocator cohort

This review describes the completed 11/24 system-allocator cohort, not the
ongoing all-game resolving cohort. It uses every completed independent king-risk
table, rather than selecting only dramatic losses. No new engine run, game or
counterfactual continuation was performed.

Of 950 searched decisions with complete tables, 858 selected an action with zero
immediate risk in the guard sample. In 90 decisions every privately legal action
had some sampled risk. Only two decisions selected a risky action when a scored,
zero-risk alternative existed. Both alternatives were outside the existing 0.2
value band, and neither decision returned more than 0.5 seconds early. Therefore
the simple “expand the zero-risk override” idea addresses only a small observed
part of the problem. This count does not evaluate a minimum-risk policy.

Among ten losses whose final decision used search, eight had nonzero sampled
risk for every action. One accepted risk despite a sampled-safe escape, and one
had zero sampled risk but missed the actual hidden promoted rook. Three other
losses ended on emergency choices. A final-decision category is not a complete
causal explanation of a game.

## Private information and the earlier game trajectory

Three examples show why avoiding the final capture is not itself a demonstrated
strength improvement:

- **1382102 White, ply 100:** `g5f6` had 201/1,000 sampled risk, versus 83/1,000
  for `g5h5`, at a recorded value difference of only 0.014. The 32 search roots
  also contained danger for both choices (4 and 3 roots respectively). White had
  already been reduced to a king and four pawns by ply 90, then three pawns by
  ply 98. The dangerous enemy king on e6 was hidden. A full-board audit shows
  `g5h5` avoids immediate attack in the recorded position; it does not show a win.
- **1382104 White, ply 104:** `h4g3` had 386/1,000 risk, versus 35/1,000 for
  `g4g5`; values differed by 0.016. Search roots already contained the relevant
  danger (11/32 versus 3/32). White promoted at ply 94 but had lost its remaining
  queen by ply 98, leaving a king and three pawns. Its last several values were
  near -0.95. The hidden rook on a3 attacked g3. The pawn alternative avoids
  that immediate attack in referee truth; later play remains untested.
- **1382111 Black, ply 105:** `f8f7` had 407/1,000 risk and `f8e7` 273/1,000,
  differing by 0.010 in value. Black had been reduced to a lone king by ply 99.
  Full-board audit shows both final choices lose immediately: a hidden pawn on
  g6 attacks f7, while a knight on d5 and pawn on f6 attack e7. Selecting the
  smaller sample frequency would not rescue this particular ending.

The observations and own-piece inventories above are available privately. Enemy
truth locations and counterfactual attack maps were inspected afterward only;
they never entered a bot decision. The geometric audit uses the stored 32 root
FENs and ordinary moves, with castling, en passant and promotion excluded from
that calculation. Search-root and independent-guard frequencies have different
sample sizes and need not be calibrated probabilities.

## Implication for the next test

Some losses need better choices much earlier, before the bot has only a king and
pawns. The prepared full-tree refinement change can affect those earlier
decisions: 428 searched turns in this cohort ended at least 0.5 seconds before
their allowance, all with near-capacity completed snapshots. It cannot add
tactical depth, recover omitted worlds, or establish that later choices improve.
The exact stop cause still needs the registered diagnostic's exception trace.

Keep the running all-game resolving study unchanged. After its completed review,
choose whether the isolated refinement diagnostic is still justified. Do not
tune the guard from these endings or report hypothetical escapes as extra wins.

Machine-readable evidence, input/replay hashes, all risky choices with safe
alternatives and the ten searched-loss root audits are in
`results/misty-policy-risk-review-2026-11-02/review.json`.
