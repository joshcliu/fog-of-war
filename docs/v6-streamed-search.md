# Can Fogitos v6 start searching while it updates its belief?

Two belief workers and two scoring workers reduced median time to finish the same search work by **8.6%** across eight private positions on Sketch5. They saved **14.6%** on the four slow positions. The search used precomputed work on just **one of those four**, and at least one child received a substantially different score from a separate Stockfish instance. Neither mode qualified for full games. [Predeclared experiment](../benchmarks/v6_streamed_search/design.md) · [All 64 replay results](../results/sketch5-v6-streamed-search-2026-11-21-v1/gate.json) · [Independent audit](../results/local-v6-streamed-search-review-2026-11-21-v1.json)

## What ran

Each lane had two physical cores and their four hardware threads. Each trial replayed the bot’s own views, previously played moves, and recorded clock, using ordinary serial v6 for the prefix. On the target turn, the filter offered compatible boards to workers that could prepare legal moves, observations and child scores while the update finished. Once the endpoint size was known, the workers could prioritize v6’s likely sample by copying its random-number generator. The main search chose its roots and weights in its ordinary order. Each fixture had two timed repetitions of each of three configurations and two additional score checks, giving 64 trials on eight distinct decisions. Runs used 24 fixed refinement passes plus ordinary settling and a 180-second laboratory response ceiling. These timings measure how quickly each configuration finishes the same configured work. [Study protocol](../benchmarks/plans/sketch5-v6-streamed-search-2026-11-21-v1.json) · [Arena resource limits](../vendor/mit-starter/README.md#runtime-and-resource-limits)

| Workers during the update | Whole-turn median | Four slow turns | Four ordinary turns | Slow turns with a prepared root ready in time |
|---|---:|---:|---:|---:|
| 1 belief + 1 scoring | 6.0% slower | 1.0% slower | 9.3% slower | 1/4 |
| 2 belief + 2 scoring | 8.6% faster | 14.6% faster | 4.1% slower | 1/4 |

Each percentage is the median of per-position time changes versus serial v6. Each position contributes equally. The four-thread configuration changed belief parallelism and scoring parallelism together, so its speedup cannot be attributed to scoring alone. Both modes matched the chosen move in both timed repetitions of all eight positions. Using workers’ values directly can change the underlying search even when its chosen move agrees. The maximum difference on a normalized child score was **0.3543**, above the registered limit of **0.05**. Recomputing those scores on the primary evaluator in its original sequence preserved the control policies. The maximum measured process-family memory bound across modes was 1,560 MiB. [Per-position measurements](../results/sketch5-v6-streamed-search-2026-11-21-v1/gate.json)

The first reserve checksum read the temporary vector after v6 had transferred its contents into its recovery checkpoint. I corrected the checksum in a separate verification build and reran all three modes on both overflow positions. All six ordered checksums for the saved 262,144 boards matched the independent Linux reference. The original 64 timing and score observations remain the data used for selection. [Supplementary verification](../results/sketch5-v6-streamed-reserve-audit-2026-11-21-v1/verification.json)

## Which boards did the solver use?

| Slow fixture | Compatible boards | Carried paths matching our current history | Fresh roots drawn | Median serial time | Median four-thread time |
|---|---:|---:|---:|---:|---:|
| White, turn 13 | 262,144 | 492 | 0 | 27.67 s | 22.89 s |
| Black, turn 14 | 262,144 | 286 | 0 | 55.54 s | 43.60 s |
| White, turn 12 | 2,810,661 | 70 | 186 | 15.78 s | 13.90 s |
| Black, turn 12 | 1,235,467 | 379 | 0 | 5.22 s | 4.59 s |

On the 2.81-million-board turn, all 186 fresh roots received a usable early evaluation on both repetitions in both modes. Those hits came from the stage where the filter already knew its endpoint size. On the other three slow turns, each four-thread run scored 1,024 boards and the actual solver used zero. The distinction is between the number of boards in the belief and how many *new* boards the solver needs after reusing the previous turn’s tree. [Ordered roots and per-case reuse](../results/local-v6-streamed-search-review-2026-11-21-v1.json)

## What to parallelize next

I checked the unmodified v6 seat in all 50 historical matched-control games from a separate experiment. Of 2,271 ordinary searched decisions, 1,332 drew zero fresh roots. Of the 94 decisions whose belief update took at least four seconds, **79 drew zero and all 79 already had at least 256 paths matching the player’s current history**. On those 79 turns the median time spent constructing the next search root set was **1.86 seconds**. Construction includes several operations. How much of that time can be overlapped still needs measurement. Deadline and emergency decisions are excluded from these denominators. [Private trace tally and pins](../results/local-v6-streamed-search-carry-2026-11-21-v2.json)

The next experiment I would test starts the existing tree’s harvest on one core as soon as the private observation arrives. That work identifies which old paths match, and recomputes their reach probabilities and the safety values used to start the next solve. If at least 256 paths match, v6’s sampler will ask for zero fresh roots for any nonempty current belief. Keep the ordinary Stockfish evaluation order, and give the worker exclusive ownership of the tree while the other core filters boards. Consume its result only after the filter validates the same history and endpoint, and discard it on recovery or a change of tree generation. Test parity first, then full-turn latency on both the 79 common cases and the cases that do require fresh roots. [Native harvest](../results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources/search.hpp) · [Previous belief-only match](../results/sketch5-v6-belief-parallel-playing-2026-11-21-v1/summary.json)
