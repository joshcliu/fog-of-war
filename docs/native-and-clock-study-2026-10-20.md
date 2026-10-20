# Native enumeration and clock-aware Fogitos

October 20, 2026. Local experiments; no upload or arena activation.

The native reference completed ten games with no timeout losses, but its explicit
state limit still caused three forfeits. The first Fogitos adaptive version
completed ten games without a resource or protocol forfeit. These are small
development samples against our earlier heuristic, not a reproduction of
Obscuro's published strength.

## Changes and fidelity

- Added an original C++ bitboard implementation of full-position enumeration,
  move application and observation generation. The Python enumerator and
  unmodified MIT referee remain independent correctness oracles.
- Materialize only sampled Python boards. Uniform sampling without replacement
  no longer scans and allocates a Python object for every possible position.
- Use native observations during tree expansion while keeping perfect-recall
  history identities and the existing solver, gadgets and Stockfish 14 evaluator.
- Correct searched repetition to distinguish pseudo-legal FoW en passant even
  when orthodox chess disallows it.
- Queue observations until the clock prompt, charging processing to our turn.
- Add a separate research policy with clock reserves, construction-cost
  estimates, smaller search-root budgets when necessary, transactional belief
  reduction and an observation-only legal fallback.

The strict reference never calls the reduction operation. Its full-state claim
still excludes exhaustive pre-root repetition histories, and its Python solver
searches much smaller trees than the published implementation. See the
[fidelity audit](obscuro-fidelity.md) and the
[paper, Appendix C](https://arxiv.org/html/2506.01242v2) for the algorithm map.

## Identical-history enumeration check

We replayed the ten prior reference games through the native tracker, providing
only each player's observations and their own moves. Every one of the **145**
previously recorded decision-position counts matched the Python implementation.
Shorter tests compare the entire sets, not just their cardinalities.

| Metric, matched decisions | Prior Python measurements | Native replay |
|---|---:|---:|
| Total observation processing | 479.648 s | 3.343 s |
| Slowest observation-processing interval | 102.281 s | 0.892 s |

The aggregate ratio is approximately **143×**. This compares original live-game
wall timings with a later replay; it is not a simultaneous controlled CPU
microbenchmark. Own-move update time is separate from this metric. Two additional
positions at which the old bot timed out exceeded the native one-million-state
limit too; they were recorded as failures, not silently truncated.

Reproduce:

```sh
.venv/bin/python benchmarks/replay_belief.py results/reference-study-3001 \
  --output results/native-replay-3001.json
```

## Paired games against the frozen heuristic

Five seeds, 5001–5005, each in both colors; 180 seconds plus 2 seconds per move;
one-second main search loop; 256-root target; one-million-position cap.
The opponent is the unchanged heuristic from commit `ff1fa97`, extracted locally
under `results/frozen-ff1fa97`. Both experiments used implementation `6372c7d`.
Timed asynchronous search is not bitwise repeatable from a seed.

| Candidate | Wins–draws–losses | Timeout losses | Capacity/protocol forfeits |
|---|---:|---:|---:|
| Strict native reference | 7–0–3 | 0 | 3 capacity failures |
| Adaptive Fogitos, retain 128 | 8–0–2 | 0 | 0 |

The three reference failures occurred as Black on seed 5002, White on seed 5003,
and Black on seed 5005. All were explicit `BeliefLimit` exceptions. Both adaptive
losses were normal king-exposure losses.

The strict reference made 147 completed decisions, averaging 1.467 seconds of
construction plus search and 0.023 seconds of observation processing. The
adaptive bot made 319 decisions, averaging 1.355 and 0.091 seconds respectively.
Game lengths differ substantially, so these means are not paired per-position
speed comparisons.

The adaptive bot used approximate beliefs on **166/319** decisions and a
depleted-belief heuristic fallback on **51/319**. Its longest recorded decision
took 4.946 seconds. It avoided a forfeit by explicitly giving up information in
some positions; zero forfeits does not mean zero risk or complete beliefs.

Paired-seed bootstrap score intervals were [0.5, 0.9] and [0.6, 1.0].
Five pairs are insufficient to establish a playing-strength difference.
The previous 5–5 Python study used different seeds and allowed local off-turn
observation work; it should not be treated as a controlled win-rate ablation.

The first launch attempt used the system interpreter for the frozen opponent,
which lacked `python-chess`. Its ten zero-ply startup failures are retained in
`results/native-reference-5001/` and excluded as an invalid environment setup.
The corrected experiment explicitly uses the project's interpreter. No played
game or candidate resource failure was removed from the tables above.

Raw replays and metrics:

- `results/native-reference-5001-fixed/`
- `results/research-5001/`
- `results/native-replay-3001.json`

## Controlled retention experiment

We replayed the ten adaptive game histories three times per configuration,
changing only the retention count and resampling seed. These are **30 tracker
runs per setting on ten histories**, not 60 independent games. Time cutoffs
were disabled to isolate the one-million-state capacity and sampling behavior.

| Retained states after the cap | Runs that eventually depleted | Observations processed before ending/depleting | Reductions |
|---|---:|---:|---:|
| 128 | 17 / 30 | 1,663 | 38 |
| 4,096 | 13 / 30 | 1,799 | 60 |

The larger set reduced observed depletion and processed about 8% more of the
recorded history. It also reached the cap more often, partly because it survived
longer. This measures consistency with observed history, not retention of the
true hidden board, posterior accuracy, or win rate.

The research policy now defaults to a ceiling of 4,096 retained states, with
smaller counts when the clock or configured capacity demands it. The parameter
remains exposed for ablations. The strict reference does not use it.

```sh
.venv/bin/python benchmarks/replay_reduction.py results/research-5001 \
  --repeats 3 --retained 128 4096 --output results/retention-ablation-5001.json
```

## Fresh validation of the larger retained set

Seeds 6001–6002, both colors, against the same frozen heuristic at 180+2:
**4 wins, no losses, no forfeits**. Of 124 decisions, 56 used an approximate
belief and 6 used the heuristic after depletion. There were eight capacity
reductions and one depletion event. The longest decision took 4.077 seconds.

This is a small fresh validation sample, not evidence of a 100% underlying win
rate. It also uses different histories from the 128-state trial, so the
fallback fractions cannot isolate the retention parameter. The controlled replay
experiment above is the relevant comparison for that question.

```sh
.venv/bin/python benchmarks/reference_match.py --candidate research \
  --pairs 2 --seed 6001 --seconds 1 --retained-worlds 4096 \
  --baseline-root results/frozen-ff1fa97 \
  --output results/research-retain4096-6001
```

## Clock stress

Six games against the MIT capture baseline, seeds 8001–8003 in both colors,
with **2 seconds initially and 0.05 seconds increment**. The requested search
ceiling was five seconds, intentionally much larger than the usable turn budget.

All six games completed normally, with no timeout, illegal move or protocol
forfeit. The candidate won all six; this weak opponent and tiny sample primarily
test operation under clock pressure.

Across 143 decisions:

- Maximum complete decision time: **0.0975 seconds**.
- Smallest clock at a prompt: **1.0483 seconds**.
- Nine preemptive belief reductions, no depleted-belief fallback.
- Average search size: 2.90 infosets, reflecting the deliberate reduction in work.

The controller preserved its clock by doing less work. These games did not
exercise every emergency path: separate tests force an enumeration deadline,
verify that it leaves the previous set intact, retry the missed observation,
and verify a legal fallback with only 0.02 seconds available.

```sh
.venv/bin/python benchmarks/reference_match.py --candidate research \
  --opponent capture --pairs 3 --seed 8001 --seconds 5 \
  --retained-worlds 4096 --base-time 2 --increment .05 \
  --output results/clock-stress-8001
```
