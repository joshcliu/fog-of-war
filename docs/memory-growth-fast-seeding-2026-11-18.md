# Memory growth: exact material seeding

The user requested 128-root growth bounded by time and measured memory, retaining
completed decisions. That candidate is implemented, but not promoted. The third
short-clock safety cohort completed eight games with seven points and no actual
forfeits. It failed admission because one game contained eight candidate and one
parent nonempty-belief emergency decisions before the first checked policy.
None of its 48 normal-clock games started; those seeds are retired.

The failure traces show 101–128 completed roots, zero solver iterations, and
about 0.42–0.44 seconds spent in initialization on affected turns. The source
reconstructs every missing-evaluation child through native FEN serialization,
Python parsing, then a material evaluator that allocates a Piece per occupied
square. Even after optional Stockfish evaluation stops, this work continues.
These observations identify avoidable work; they do not prove its isolated
contribution until the paired timing test runs.

The new default-off optimization copies the already parsed parent, applies the
native child action, and counts material with bitboards. It preserves the
existing piece values, tanh scale, king-imminence treatment, terminal overrides,
Stockfish scores and complete expansion transaction. Non-chess rules retain
their original implementation. No native or Stockfish binary changes.

Qualification requires exact agreement against native child FENs for captures,
castling through attacked squares, en passant, promotions, king adjacency and
terminal transitions, with both perspectives and supported evaluator settings.
The paired material path must be at least 1.5 times faster. Five private-history
cases then exercise default-off parity, fixed-work candidate/parent parity,
forced material paths, interrupted evaluation, first-policy timing, subsequent
deadline publication and memory pressure. Three cases reproduce the consumed
failure; two are selected by a frozen hash ordering from unused archive games.
These are mechanics tests, not strength games. Inputs contain private views and
own moves, never referee positions.

Only a passed qualification and independent audit permit a fresh eight-game
30+0.5 safety cohort, followed by 24 games against frozen v5 and 24 against a
node-limited parent with the same exact seeding optimization, at 180+2. Fresh
seeds are preregistered. Both 24-game screens need at least 15 points, zero
forfeits and clean decision/provenance checks. No automatic promotion or upload.

Other v5 investigations remain designed in
[the audit](memory-growth-and-v5-audit-2026-11-18.md): time spent repeatedly solving
the entire tree versus expanding it, saturation of nonterminal value scores,
and repeated policy/risk-table construction. They remain separate from this
equivalence optimization, so a changed score has an identifiable intervention.
