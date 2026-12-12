# Search cancellation diagnostic — November 4, 2026

**Completed: all 13 registered processes passed.** It ran after the unchanged
24-game local material-guard screen finished. The Linux timing study is separate
and unchanged. This is an observability
diagnostic, not a new playing candidate or a strength evaluation.

## Observed cancellation paths

The two fixed-work parity pairs matched. In both seeds for the earlier, ply-70
private-root context, the observed exception was `bounded tree capacity` after
0.173–0.193 seconds. The saved checkpoints contained 7,613/7,722 nodes and 224
iterations. In both seeds for ply 72, the exception was `whole-turn search
deadline` after about 4.864 seconds, with 1,631 saved nodes and roughly 110,000
iterations. Unobserved controls had comparable durations. This distinguishes
capacity cancellation from deadline cancellation in these contexts.

These tests re-rooted from logged private search samples. They do not exactly
reproduce the original retained belief, timing or random trajectory, and do not
establish that a different move would win. The later position's many iterations
are not evidence of increased search depth. The [independent terminal review](../results/misty-lazy-material-terminal-review-2026-11-04-v1/review.json)
verified the process ledger, raw results, constructor/parity contracts, frozen
inputs and reported reasons. No candidate was promoted by this diagnostic.

The separately registered local larger/deeper-search screen has now started
after both predecessors finished cleanly and its reporting contracts passed.
Its candidate is the previously safety-tested composition; this diagnostic did
not modify it or combine it with the material optimization. Strength remains
unproven until that screen and independent Linux validation finish.

The local White 2173103 loss had a searched decision at ply 70 that finished in
0.485 seconds despite a five-second allowance. Its saved solution reported
7,855 nodes, 224 iterations and an interruption. The frozen solver catches
`BudgetExpired` internally and returns its most recent complete solution. Its
caller records that it was interrupted but loses the reason. A stored solution's
node count can also precede the actual interruption. These records alone cannot
distinguish a tree-capacity stop from other cancellation paths.

The diagnostic observes construction of the existing exception inside a scoped
context. It preserves the exception class, arguments, catch behavior and complete
policy checkpoint. It records the reason, phase and already-saved solution
counters, with no new native query, world sampling, or evaluator call. The original
exception constructor is restored on normal return and errors; nested observers
are rejected. No installed or frozen source is edited, and no playing launcher
imports this feature by default.

The registered sequence is 13 processes: constructor/cleanup contracts, two
fresh fixed-work parity pairs, then observed/unobserved decisions on the loss's
plies 70 and 72 with two fresh seeds each and reversed arm order. Both sides use
the same lazy-material policy. The positions are explicitly re-rooted from
logged private search roots, with delivered private history used to verify them.
They are development contexts, not full retained-belief reproductions, held-out
strength evidence or alternate game rollouts.

The runner waits for the local compute lock and additionally requires its
predecessor to have completed all 24 games with clean audits and zero technical
failures, regardless of score. Every diagnostic then runs sequentially at nice 10,
with the existing six-GiB RSS watchdog, four Rayon threads and one BLAS thread.
The diagnostic's wall cap is 900 seconds after lock acquisition; each child has
a 45-second cap. It uses no GPU and rebuilds no native code.

Fixed-work policy/roots/RNG fingerprints must match. Full-turn probes must retain
legal decisions, correct current private snapshots, complete mandatory scans and
clean deadlines/UCI state. An interrupted observed solve must report a search
cancellation. No requirement is imposed that the capacity hypothesis reproduce:
its absence is evidence to retain. Any integrity failure stops the study with
every attempted case preserved. No games, parameter change or promotion follows
automatically.

- [Observer](../benchmarks/misty_search_stop/observe.py)
- [Locked runner](../benchmarks/misty_search_stop/study.py)
- [Protocol with 964 immutable input pins](../benchmarks/plans/macos-misty-search-stop-2026-11-04-v1.json)
- [Live diagnostic state](../results/macos-misty-search-stop-2026-11-04-v1/progress.json)
- [Original loss evidence](../results/misty-belief-flow-review-2026-11-04/lazy-material-first-loss.json)

The goal remains fresh >=18/24 Linux scores against the frozen incumbent and
every strong stored comparison bot. This diagnostic cannot satisfy any of those
scores. It is intended to make the already-prepared larger/deeper-search test
interpretable, while completed cohorts remain the basis for strength decisions.
