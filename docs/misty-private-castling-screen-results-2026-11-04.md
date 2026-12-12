# Solver repair screen and private-position diagnostics

The corrected opponent-reach update plus private own-castling-history key scored
**11.5/24 (8 wins, 7 draws, 9 losses)** against frozen Mac Idle Budget. All 24
full-length 180+2 games completed; the independent terminal audit passed. The
candidate missed the 15-point advancement threshold. No Linux revalidation,
confirmation or promotion follows from this screen.

The source corrections passed their correctness tests, but that did not translate
into a measured playing-strength improvement. Preserve the original candidate
and all losses, including the earlier failed safety studies.

## A complete-support loss

At Black 2323104 ply 21, all six compatible worlds entered search. The bishop
capture `Bg7xc3` exposed Black's queen to a visible rook. Both guards completed;
no pruning, empty support or expired guard explains this decision.

The five-process diagnostic passed. Frozen parent and repaired solvers both
chose `Bg7xc3` after 512 and 4,096 fixed-work iterations. Direct completed-tree
values agreed closely with accumulated action values. In the repaired 4,096-pass
probe, its uniform mean was +0.01669 versus accumulated +0.01669; `Qd6b4` was
−0.40095 versus −0.40052. Stale averaging is not the observed explanation here.

The six per-world values for the bishop capture were negative with White's king
on c1 (−0.410, −0.726, −0.422) and positive with its king on e1 (+0.578, +0.619,
+0.461). The frozen depth-one post-action evaluator also preferred the bishop
capture on average (+0.263), with zero evaluator fallbacks. This is a concrete
uncertainty/value-model issue, not proof that the evaluator is wrong or an
alternative move wins. The fixed-work probes explicitly reroot recorded private
supports; they do not reproduce the original timed search trajectory. The
512/4,096 settings use different seeds, so their differences are not a clean
iteration-count effect.

## Expansion initialization

Separate native fixtures confirmed that `seed_expansion` can overwrite an already
visited information set's regrets when expanding another history. The fixtures
establish mutation after visits; their first preference was already initialized,
so they do not by themselves prove accumulation beyond that initialization.

A paired real-search trace then reproduced two regret resets and two policy
changes in the six-world endpoint: 38 seed calls, five on visited information
sets. The related three-world endpoint had 18 seed calls and four visited
reseeds, but zero regret changes. Traced and untraced runs matched exactly in
move, values, policy, ordered roots, random state, guards and work. Added getter
time was 1.33 ms and 0.48 ms respectively. All clock, evaluator and provenance
checks passed.

This supports a separate initialization-only patch, not combining the failed
solver repair with the timing experiment. The author thesis describes
initialization when the **first** history in an information set is expanded;
see the [source review](misty-seed-initialization-2026-11-04.md). A seed-once
candidate still needs default-off parity, explicit reset/carryover controls,
fresh private-position validation and safety before any strength test.

Evidence:

- [Screen](../results/macos-misty-private-castling-screen-2026-11-04-v1/summary.json)
- [Independent audit](../results/macos-misty-private-castling-screen-review-2026-11-04-v1/gate.json)
- [Six-world diagnostic](../results/macos-misty-six-worlds-diagnostic-2026-11-04-v1/gate.json)
- [Native state diagnostic](../results/macos-misty-seed-state-diagnostic-2026-11-04-v1/gate.json)
- [Read-only occurrence/parity diagnostic](../results/macos-misty-seed-occurrence-2026-11-04-v1/gate.json)
