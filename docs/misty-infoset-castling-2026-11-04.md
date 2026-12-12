# Search information sets omit known castling rights

The corrected reach solver passed its local analytic, native parity, Kuhn and
private-turn checks. Its first standard-clock wire game then **forfeited at
ply 38**: the new consistency guard rejected unequal action sets at one shared
information set. The failed game is retained as a zero-point candidate result;
the remaining seven safety games and all strength games did not launch.
See [prior correction evidence](misty-counterfactual-repair-results-2026-11-04.md).

## What the diagnostic captured

The first bounded structural inspection expanded hypothetical descendants from
four recorded private root sets. It found no mismatch; three cases reached the
65,536-node limit. That negative result remains preserved.

A separately registered four-query diagnostic reconstructed White's private
history through ply 38, with four fresh seeds and no referee truth. All four
reconstructed an exact, untruncated belief of 98 boards. One query captured a
conflicting pair; the other three did not. This reproduces the failure class,
not the precise original random search tree.

The captured modeled boards were:

```
1r2k2r/1q3p1p/b3p1pP/p1PpN3/2P1n3/4BQ2/PP3PP1/R2R2K1 b k - 0 20
1r2k2r/1q3p1p/b3p1pP/p1PpN3/2P1n3/4BQ2/PP3PP1/R2R2K1 b - - 0 20
```

The only FEN difference is Black's kingside castling right. Both nodes had the
same private observation, own pieces, en passant field and native information-set
identifier. One allowed `e8g8`; the other did not. Independent FoW referee action
sets agreed with both native action sets. This is an omitted state variable in
the information abstraction, not belief depletion or evidence of a random hash
collision.

The upstream native key rolls visible observation components along the search
path. It does not include the acting player's own castling rights. From our
perspective those rights can be uncertain for the opponent; the opponent knows
whether it has moved its own king or rook. Treating those possibilities as one
opponent decision state incorrectly forces a common action menu.

## Next bounded change

Refine the opt-in solver's information-set identity using only the **acting
player's own castling rights**. Preserve the old default and all frozen artifacts.
Do not split on hidden opponent pieces, opponent rights, Stockfish score, or the
true board. Compose this necessary abstraction repair with the already tested
reach correction, without timing, larger-tree or evaluator changes.

Before new games, require synthetic same-observation castling examples, controls
that hidden opponent-only changes remain merged, unchanged default-off behavior,
the independent regret/Kuhn gates, and fresh private-history queries. Keep
strict action-set rejection for other inconsistencies. Then preregister fresh
safety games; no failed seed or score is reused. This repair is designed but
**not yet implemented or tested**.

Evidence: [capture protocol](../benchmarks/plans/macos-misty-infoset-capture-2026-11-04-v1.json),
[sealed analysis](../results/macos-misty-infoset-capture-2026-11-04-v1/castling-analysis.json),
[failed wire game](../results/macos-misty-counterfactual-wire-2026-11-04-v2/short-2262101-white/replay.json).
