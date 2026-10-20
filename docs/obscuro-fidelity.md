# Obscuro reference reconstruction

Status: independent, paper-based **research reference**, not the authors' bot or
an independently validated reproduction of its playing strength. The earlier
`agent/` bot is a one-step particle heuristic and remains a separate comparator.

Specification: Zhang and Sandholm, [Obscuro, arXiv v2](https://arxiv.org/html/2506.01242v2),
February 28, 2026, especially Appendix C and Figures 8–12. The evaluation transform
is specified in [ZS21, Appendix D.1](https://arxiv.org/html/2106.06068): depth-one
centipawn values are mapped to `tanh(cp / 600)`.

## Implementation map

| Component | Our implementation | Verification |
|---|---|---|
| Possible positions | Native C++ enumeration, filtering the complete observation including its visibility mask; never particle-resample in the reference. Python oracle remains selectable. Explicitly fail above a configurable capacity. | Both-color full-set comparisons, independent referee move/observation/successor checks, transactional capacity test, historical replay counts. |
| Search roots | Uniform sample without replacement to a minimum of 256 actual-infoset nodes, or all positions if fewer; retain additional carried nodes. | Per-move position/root counts; no reduced-root setting in the main study. |
| Information sets | Intern sequences of private observations and own actions; both players receive an observation after every ply. | Different histories with identical current observations remain distinct. |
| Subgame reconstruction | Preserve the old tree and regrets; retain the current infoset and opponent-indistinguishable off-path histories. Their decisions remain optimizable. | Constructed order-two carry test and real-game off-path counts. |
| Alternate values | Refresh conditional blueprint values before reconstruction; subtract positive counterfactual gifts, including the old gadget-root decision. Fresh roots give the opponent perfect information and use the smaller of the depth-one evaluation and previous search value. | Gift tests and analytically solvable gadget games. |
| Root policies | Separate predictive regret minimizers for Resolve entry decisions and Maxmargin selection; half-uniform, half-blueprint prior. Blend using the maximum entry probability. | Safe mixed and unsafe pure two-world games. |
| Solver | Alternating PCFR+ passes, counterfactual reach weights, shared infoset updates and pruning of zero opponent reach. | Kuhn poker value and independently enumerated best-response gap; matching pennies. |
| Expansion | One solver and two expansion workers; alternate the exploring player, mixing uniform positive support with variance-based PUCT. New infosets start at their best evaluated child. | Expansion/variance tests; real-game metrics. |
| Leaf evaluator | Official Stockfish 14, default NNUE, one thread per engine, depth-one MultiPV. Terminal utilities override chess evaluations. | Pinned source/network hashes, version assertion, native evaluator test. |
| Move selection | Last iterate; mix only when all Resolve entry probabilities are zero; at most three actions, with other actions stable since half the search time. Move excluded mass to the top action. | Purification test. |

The paper uses these mechanisms together; implementing CFR alone would not make
our previous bot an Obscuro implementation. Mapping the mechanisms is necessary
but is not evidence that our code has identical behavior.

## Explicit differences and unresolved reproduction details

1. **Implementation and throughput.** `native/obscuro.cpp` now runs the entire
   reference and adaptive extension in C++17. Stockfish 14 is a separate native
   process accessed directly over UCI. `reference/*.py` and `research/*.py` remain
   validation oracles. C++ uses a mutex to serialize solver/tree access, while two
   expansion workers evaluate leaves outside that lock. This removes the Python
   traversal overhead without permitting data races. C++ uses `mt19937_64`;
   Python uses its own RNG, so identical seeds do not give identical sampled
   trees. Timed parallel searches are asynchronous and not bitwise reproducible.
   Faster execution is not evidence of the authors' published playing strength.

2. **Course rules.** The C++ rules backend is independently checked against the
   unmodified MIT referee. Native tree moves and observations use that backend;
   Python oracle tree moves use the referee. On the Python entry point,
   `--backend python` selects the slower original belief oracle. Neither backend
   reveals empty pawn diagonals. The
   referee adjudicates the real match's repetition and clock rules.
   Stockfish's orthodox castling legality differs from FoW: if castling through or
   out of check is a nonterminal FoW move, its child is evaluated separately at
   depth one. This is a recorded exception to one parent MultiPV call.

3. **Historical repetition.** The full position set merges identical positions
   with the same rights, raw en-passant square and move counters. It does not store
   every possible repetition history that led there. Fresh sampled roots therefore
   cannot recover repetitions before the sampled root. Carried subtrees retain
   their searched move stacks; future repetition is checked within those stacks.
   Searched repetition now uses the course's pseudo-legal en-passant equivalence,
   correcting the earlier use of orthodox repetition. Missing pre-root history
   can still misvalue draws. The position set is exhaustive for the modeled
   observation/movement process, not for all full game histories including draws.

4. **Gadget reconstruction conventions.** A newly sampled opponent infoset receives
   initial blueprint reach weight one. When every carried counterfactual reach in
   a group is zero, the within-group distribution defaults to uniform. The previous
   search value is the current profile's conditional value at our actual infoset
   (uniform over its roots when its reach is zero).
   These are explicit choices where matching an author implementation requires
   more than the published pseudocode. Gift values are recomputed in the old
   gadget's counterfactual units; gifts from deleted gadgets are not double-counted.

5. **Budgets.** `--seconds` is the expansion/solver-loop budget, after complete
   root construction. The solver then runs for another 10% after stopping the
   expansion workers. Enumeration, construction, in-flight expansions and that
   settling time all count against the course clock. There is no hidden reduction
   of the 256-root setting to meet the budget. `--worlds` below 256 and fixed-round
   serial mode are diagnostic configurations, not the main reference setting.
   The study records the actual configuration rather than treating a shorter
   search as a reproduction of the paper's timing.

6. **Resource limits.** The one-million-position cap raises an error rather than
   silently inventing or discarding beliefs. Local subprocess games enforce real
   clocks and protocol rules but do not reproduce the arena's CPU/memory sandbox.
   The bot now queues observations until the clock prompt, so local games charge
   its enumeration to the turn even though the local referee does not freeze
   inactive processes. Hardware scheduling and resource isolation still differ.
   Large information sets can still cause timeout or memory failure.

7. **Coverage.** Small-game analytical tests can find solver and information leaks;
   they cannot establish full Obscuro equivalence. No match against the authors'
   executable, no published-strength reproduction, and no rated arena evaluation
   have been completed. Treat results as comparisons against **our reconstruction**.

## Public implementation audit

No author-maintained release was found in the paper links or author homepage
checked during this work. That is a search result, not a claim that none exists.
We inspected [opowell/obscuro-chess](https://github.com/opowell/obscuro-chess)
(commit `3d41b35eb8100aa06acd993fe5bbbf9357cd538d`) and its `obscuro-ai`
submodule (`fd91cdab8dddd8e7ed591c4d060665267f281f5b`) as a comparison.
Its current-observation abstraction, observation timing, retained subgame roots,
and evaluator configuration differ from the target above. Its existing preset
was therefore not adopted as the reference. No source from that repository is
vendored in this implementation. The [Misty write-up](https://brianhliou.com/posts/misty-fog-of-war-engine/)
also describes approximations rather than an exact reproduction.

## Build and run

```sh
make reference-setup
make test
.venv/bin/python benchmarks/reference_match.py --pairs 5 --seed 3001 --seconds 1
bash run_reference.sh --seconds 1
bash run_research.sh --seconds 1
# Longer main search loop (still charged to the real game clock):
.venv/bin/python benchmarks/reference_match.py --pairs 5 --seed 4001 --seconds 5
```

The build script pins official Stockfish commit
`773dff020968f7a6f590cfd53e8fd89f12e15e36` (`sf_14`) and NNUE SHA-256
`3475407dc19973ea44467678634cce023d620e419770c111cc8937fe6689ec87`.
Only an obsolete clang build flag is removed. The source, network, engine binary,
GPL license and build manifest stay locally available; generated assets are not
committed or added to the submission ZIP. Any later binary distribution needs its
corresponding Stockfish source and GPL notices.

The benchmark defaults to the C++ executable; `--implementation python` and
`--opponent-implementation python` select the retained Python oracles.
The benchmark saves complete referee replays, clock/protocol failures, per-move
metrics and hashes of source, referee and engine. Training and extensions should
be separate from this reference. Improvements should be tested with paired colors,
fresh seeds, fixed resources and ablations; timeout losses must remain in scores.

## Resource-aware Fogitos extension

The native `--mode research` controller (ported from `research/bot.py`) builds
on this reconstruction but is **not** the faithful reference. It budgets a turn
using the increment plus 1/35 of the remaining bank,
reserves response time, estimates root-construction cost, and can reduce the
number of fresh roots. It checks a deadline during native enumeration and search.
If enumeration exceeds its capacity or time allocation, it uniformly retains
up to 4,096 states from the last complete set and retries the same observation.
`--retained-worlds` controls this ceiling; the initial experiment used 128.
The allowance is reduced further when the remaining clock or capacity is small. This is
explicitly logged as approximation; it can exclude the true state. An empty set
or exhausted search uses the observation-only heuristic from `agent/policy.py`.
The heuristic itself receives no hidden board.

Native enumeration is transactional: interruption leaves the previous complete
set unchanged. Own-move updates are deferred to the following turn to keep the
response path short, and are charged to that following turn. Engine calls have
a short timeout in the extension; an interrupted, half-built gadget is discarded.
These are practical controls, not an operating-system real-time guarantee.

The optional `--recovery-checkpoints 2` experiment saves two earlier broad
beliefs and a log of subsequent private observations and own moves. If the
working belief depletes, it tries fresh samples from those checkpoints and
replays every intervening event. Only a complete successful replay replaces
the live belief, and the search tree then restarts. Attempts have a separate
clock allowance and failed attempts retain the heuristic fallback. This can
recover consistency, not guarantee the true hidden board or a calibrated
posterior. It adds memory use and remains disabled by default. The strict
reference never saves, resamples, or recovers checkpoints.

Run locally with:

```sh
bash run_research.sh --seconds 1 --seed 1
bash run_research.sh --seconds 1 --seed 1 --recovery-checkpoints 2
.venv/bin/python benchmarks/reference_match.py --candidate research --pairs 5 --seed 6001
```

See the [checkpoint study](checkpoint-recovery-2026-10-20.md) for the controlled
replay, profile, fresh match results and C++ port assessment.
The subsequent [complete C++ port](cpp-port-2026-10-20.md) removes Python from
both agents' runtime. It preserves checkpoint recovery as an opt-in experiment.
