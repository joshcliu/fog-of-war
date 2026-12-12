# Arena compute and weak-control comparison

The user proposed that arena CPU throughput may cause less useful search than
Sketch5 or the laptop, and requested a local rules-bot comparison. This is a
plausible hypothesis, not a demonstrated explanation of the arena results.

The official [runtime README](https://www.mit.edu/~6.7980/fow/starter/README.md)
was fetched again on November 6. Its SHA-256 is
`8f61c44e2eb6f4cc3dd41262d58f0925d6cd914e7857d078ca111a0bea429b71`, identical
to our cached copy. It specifies two physical cores/four hardware threads,
4 GiB per bot, gVisor, and suspension of the entire bot process tree between
turns. Sketch5 has the same allocated core count, but different hardware,
native Linux and an 8 GiB address-space limit. The Mac is a third environment.
Equal core counts and turn times do not establish equal search throughput.

The submitted adapter explicitly sets `RAYON_NUM_THREADS=4` and
`OPENBLAS_NUM_THREADS=1`; no missing Rayon limit was found. The controller gives
belief maintenance up to one second initially, sets a search deadline before
the final guard reserve, and can also stop at the 8,192-node tree capacity.
The existing `searchInterrupted` field conflates several reasons. The arena
survey measured total charged time but did not recover internal search work.
Its median 3.846-second move therefore cannot prove either adequate search or
CPU starvation. See [the 150-game survey](arena-v3-survey-2026-11-05.md).

## Registered local pilot

[Protocol](../benchmarks/plans/macos-rules-baseline-performance-2026-11-06-v1.json)
and [runner](../benchmarks/misty_rules_baselines/study.py) use the qualified Mac
combined-correctness/EP parent, with its existing roots, belief capacity, tree
capacity, evaluator, guards and timing. The dormant information-cost native
fields remain disabled; neither information cost nor the catastrophe shortcut
is combined with this comparison. This is a Mac build, not execution of the
Linux arena ZIP.

The two explicit controls are:

- `vendor/mit-starter/uniform_random.py`: uniformly samples reconstructed legal
  actions, with own castling history and en-passant inference.
- `vendor/mit-starter/baseline.py`: the cached official starter; prefers visible
  captures and promotions, with seeded random tie breaking and no search. As
  documented upstream, it intentionally omits en passant.

Neither is claimed to reproduce Foggy Fischer or another team's private code.
Each receives eight full games, four balanced-color pairs, at 180+2 and a
1,000-ply ceiling. All 16 games finish regardless of score unless a technical
or integrity failure stops the study. This pilot does not satisfy the five-bot
goal roster or authorize a release.

Before those games, exception-observer contracts, the existing random-policy
test suite, two fixed-work parent/observer parity pairs and four capped startup
games must pass. The new observer records the reason and phase whenever the
existing `BudgetExpired` exception is constructed, preserving its exact type,
arguments and handling. It also records self CPU time and completed-policy
component timings. Fixed-work parity must preserve actions, policy, values,
roots, RNG, guards and private input.

The referee now uses its turn-control hook with a local process-group freezer.
Both players and their children stop after initialization and every move;
observations queue until the next turn, and suspension overhead is outside the
charged decision interval. The runner verifies stopped process states, samples
aggregate CPU/RSS, and saves every isolation event. This tests turn isolation;
it does not recreate gVisor, enforce an arena cgroup quota, or make the Mac CPU
equivalent to the server. Self CPU excludes the live Stockfish child; the
separate process-group snapshots include it at finite sampling resolution.

The study was dispatched at 02:28 UTC and is waiting for the existing local
compute lock. The preceding screen and queued audits remain intact. No result,
parity pass or baseline score is claimed before execution. Its output will be
`results/macos-rules-baseline-performance-2026-11-06-v1/`.

At approximately 02:50 UTC, all observer contracts, the 13 random-baseline
tests, both exact fixed-work parity pairs and all four capped startup games
passed. The 16 full games then began. Startup isolation verified that both bot
process groups stopped between turns, with sampled bot RSS below 502 MB.
The startup probes are diagnostics and do not contribute to the game score.

The four White startup decisions expired at the search deadline; the four
Black decisions stopped at tree capacity. In the first White turns, roughly
419,000 solver iterations visited a 129-node tree over 4.85 seconds. The first
Black turns stopped around 7,950 checkpoint nodes in 0.18–0.21 seconds. This
demonstrates distinct work-allocation limits on this Mac; it does not establish
arena throughput. Solver component timings overlap (expansion includes child
evaluation), so they must not be summed as disjoint CPU costs.

## What to profile if the environment gap persists

gVisor's [performance guide](https://gvisor.dev/docs/architecture_guide/performance/)
distinguishes native CPU execution from the additional layers involved in system
calls. Its numerical examples mostly use an older `ptrace` platform, so they
cannot supply a slowdown factor for this arena. The arena's precise gVisor
platform and CPU model are not established here.

Our Stockfish reader already reads up to 64 KiB at a time; this is not a
one-byte pipe-reading bug. Each depth-one evaluation still flushes separate UCI
`position`, `go` and, when needed, `MultiPV` commands, then waits for output.
Short evaluator requests could therefore be more sensitive to sandbox IPC than
long native CFR loops. This is a code-grounded hypothesis, not a measured cause.

After the current pilot, the useful diagnostic is to separate native solver
work, belief-update work and evaluator/pipe time on fixed private inputs. A
possible independent optimization is coalescing the ordered UCI command lines
into one write without changing evaluator state, position order, hash reuse,
depth or results. It would need exact transcript/result parity and cancellation
tests, including rollback of an unsent `MultiPV` update. It is not implemented,
registered for games, or included in any active bot. Blindly increasing a turn
budget would not distinguish CPU throughput, IPC costs, tree capacity and
already-discarded belief support.

## Interpretation and next step

### Completed local pilot

All 16 full games completed at 03:00 UTC. The unchanged Mac parent won **8/8
against uniform random legal play and 8/8 against the capture-first starter**,
with zero forfeits or technical failures. All saved per-game audits passed,
including private observations, clocks, artifact identity and between-turn
process-group suspension. The completed metadata review is
`results/macos-rules-baseline-performance-2026-11-06-v1/completed-metadata-review.json`.

Across 243 candidate decisions, 242 used search and one used the existing book;
none used emergency play. Of the search decisions, 132 stopped at tree capacity
and 110 at the search deadline. Another 27 commit-stage deadline events were
recorded; these are separate events, not additional turns or process failures.
The completed-policy retention behavior remained unchanged. Sampled peak bot
group RSS was 714 MB. These samples are not a continuous memory-limit audit.

Tree-capacity turns had median wall times of 0.675 seconds against random play
and 0.342 seconds against capture-first. Deadline turns had medians of 4.851 and
4.691 seconds. The CPU/wall ratio of the main process on deadline turns was
approximately 0.99; this shows substantial local work, not arena CPU behavior.
It also explains why increasing a time ceiling alone would not extend every
search: many decisions first hit the separate 8,192-node bound.

The first balanced-color pair against each opponent was inspected. Their final
losses included leaving a king on an exposed rook or queen line; our final
searched beliefs in those four games were nonempty and exact. These are useful
weak controls, not a replica of Foggy Fischer or evidence that deployment is
equivalent. No release or general-strength claim follows from this pilot.

### Why this does not explain the Foggy Fischer losses

The cached six games are against **Foggy Fischer v4**, and our result was
0W/1D/5L. In all three games where it played White, its first five moves were
`g1f3 d2d4 c2c3 a2a4 a4a5`. The per-game median opponent move time was
3.006–3.012 seconds. This is evidence of consistent behavior or initialization;
it does not identify its source code. A fixed-seed random policy, opening book,
rules or search could each create consistency. The uniform-random control uses
fresh registered seeds, so these are not equivalent opponent distributions.

Four losses first reached material leads of +9, +3, +7 and +6. In
[klu5y3u2](https://www.mit.edu/~6.7980/fow/?tab=arena&game=klu5y3u2), our
`37...Rxa5` (`b5a5`, ply 74) allowed the already visible pawn on b4 to capture
the rook at ply 75; we did not recapture on the following turn. This is a
concrete decision to reproduce. It does not distinguish a search-model error,
insufficient work, or an incomplete guard without internal telemetry. The
full private-position/material evidence remains in
`results/arena-fogitos-v3-monitor/survey-foggy-detail-2026-11-05.json`.

The 16 local wins therefore do not resolve the deployment discrepancy. The
next diagnostic should hold private history, bot artifact and seed fixed,
then compare completed work and decisions under controlled throughput. It
should include the arena blunder positions, not just fresh games against a
different weak opponent. The subsequent [controlled scheduling diagnostic](arena-cpu-replay-2026-11-06.md)
found reduced solver work and an incomplete defensive check, but no changed
final moves in its five attempted matched pairs. Its registered error-field
gate stopped the run on a caught deadline; two decisions remain unattempted.
The [guard follow-up](catastrophe-cpu-stress-2026-11-06.md) completed two additional
checks with the existing shortcut, again without changing the paired moves.
This establishes compute sensitivity, not that CPU differences caused the
Foggy Fischer losses.

### Opening timing signal from existing games

A metadata-only comparison of the already audited 150-game arena snapshot and
the 24-game Linux arena-terminal study's **unchanged parent** found exactly
matching initial private observations and clocks by color:

| First turn | Arena v3, 75 games per color | Linux EP-repaired parent, 12 per color |
| --- | --- | --- |
| White median charged seconds | 4.8569 | 4.8540 |
| Black median charged seconds | 1.3651 | 0.4571 |
| Black charged range | 1.0861–4.9475 | 0.4333–0.6251 |

Every White opening was `e2e4`. Black's seeds and selected moves differ, so the
roughly threefold median duration is **not** an equal-work CPU-speed estimate.
However, every measured arena Black opening took longer than every Linux
opening in this comparison. This supports prioritizing the environment question
without establishing that the arena is CPU-throttled or that timing causes the
losses. White's near-identical duration is a deadline effect, not throughput
parity. Linux Black telemetry shows 20 compatible boards, 320–768 completed
iterations and 7,369–7,960 checkpoint nodes; no corresponding work counters are
available from the arena archive.

The exploratory script is
`benchmarks/misty_rules_baselines/opening_metadata.py`; input hashes and all
samples are in
`results/arena-fogitos-v3-monitor/opening-runtime-metadata-2026-11-06-v2.json`.
The first exploratory file is preserved with zero Linux samples because its
glob omitted the `game/` subdirectory. V2 fixes the file selection, requires
all 24 Linux games and both 75-game arena color groups, and verifies matching
private inputs. Neither pass executes a bot or adds strength games. The Linux
parent contains the EP/error-containment repair; opening turns have no EP
capture, but this is still a version caveat rather than exact artifact parity.

A loss to these controls would give a concrete private trajectory to inspect,
including whether belief support vanished or a capacity/deadline stop left an
inadequate policy. Strong results would justify a separate matched-input CPU
stress comparison and production telemetry; they would not prove that arena
hardware caused the deficit. No new arena package has been uploaded.
