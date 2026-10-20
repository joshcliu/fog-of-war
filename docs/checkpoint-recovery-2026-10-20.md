# Checkpoint recovery and C++ port assessment

Local research extension to our independent Obscuro reconstruction. This is
not the authors' executable, an arena submission, or a verified reproduction
of the paper's strength.

## What a C++ port would mean

Stockfish is already a C++ executable. Our Python adapter sends UCI commands
through `python-chess`; a C++ process can use the same executable and protocol.
The original project's native rules and belief enumeration are already C++.
The remaining Python components include tree construction, history/information
set management, PCFR+ traversal, subgame reconstruction, and the controller.

A staged port should preserve the Python implementation as a correctness oracle.
The measured first target is tree expansion and evaluation plumbing; CFR can
then move to native arrays as trees get larger. Compare fixed trees, regret
updates, and fixed-budget games along the way. More throughput
does not automatically fix approximation, retention, or modeling mistakes.
Our profile is diagnostic serial execution with fixed rounds; it is not an
estimate of a hypothetical C++ implementation's speedup.

Primary reference: [Stockfish integration documentation](https://official-stockfish.github.io/docs/stockfish-wiki/Developers.html#using-stockfish-in-your-own-project).
Algorithm target: [Obscuro, Appendix C](https://arxiv.org/html/2506.01242v2).

## Research hypothesis

When the adaptive bot discards possible boards, its surviving set can later
become inconsistent with a new observation. Previously this permanently
disabled the game-theoretic search for the rest of the game.

The optional `--recovery-checkpoints 2` extension keeps the earliest broad
pre-reduction belief and the latest such belief, including the own-move versus
opponent-move protocol phase. It records subsequent own moves and observations.
On depletion it draws a fresh sample from a checkpoint and replays the entire
recorded suffix, without consulting the referee's hidden board. Only a fully
successful replay replaces the live belief; an unsuccessful attempt changes
nothing. A recovered belief starts a new search tree.

At most four attempts run per turn, within the smaller of one second and 20%
of the turn allocation, with time left for a response. The bot skips checkpoint
copies when its estimated clock allowance is too small. Failed recovery retains
the legal heuristic fallback, and a later turn may try again using additional
evidence.

This restores consistency when successful, not the true hidden board or a
calibrated posterior. Two checkpoints cost extra memory, up to twice the
configured state capacity in stored positions. Native copies and own-move
updates are not preemptible, so this remains a practical clock controller,
not a hard real-time guarantee.

## Fixed-round search profile

Eight Black decisions on the existing `7001-black` private history, 256 target
roots, 20 serial expansion/solver rounds per search, four-million-state cap.
Only observations and the agent's own recorded moves enter the bot.

The profile found that terminal detection generated *every* pseudo-legal move
merely to test whether a move existed. Using the first yielded move preserves
the test's result and reduces work. This shared optimization applies to both
the reference and adaptive bot.

| Diagnostic | Original | Early-exit terminal test |
|---|---:|---:|
| Total profiled search time | 10.970 s | 7.217 s |
| Terminal test cumulative time | 4.551 s | 0.452 s |
| Terminal test calls | 117,981 | 117,981 |

All eight strategies, root counts, carried/off-path roots, information-set
counts, expansions, iterations, gadget values (`pmax`) and Stockfish call counts
matched exactly. This is about 34% less time **under this profiler**; profiling
overhead and a single early-game history prevent a general match-speed claim.
The remaining profile includes substantial board-copy/move work and UCI output
parsing, so porting only CFR arithmetic is not the first priority demonstrated
by this workload.

Raw profiles: `results/reference-profile-7001.json` and
`results/reference-profile-fast-terminal-7001.json`, with `.prof` files alongside.

## Identical-history checkpoint comparison

Twelve existing game histories (ten from `research-5001`, two from the previous
head-to-head), each with three resampling seeds: **36 tracker runs per setting**.
Both use a one-million-state cap and 4,096 retained states after capacity failure.
Only the recovery setting differs. Ordinary enumeration has no time cutoff in
this experiment; each recovery has at most four attempts and a two-second bound.
The live controller uses a smaller, clock-dependent recovery allowance.

| Metric | Recovery disabled | Two checkpoints |
|---|---:|---:|
| Runs ending with unresolved depletion | 16 / 36 | 9 / 36 |
| Observations processed | 2,094 | 2,142 |
| Successful recovery events | 0 | 9 |
| Total replay time | 121.35 s | 133.67 s |

Some successful recoveries later deplete again. These are repeated runs on
shared histories, not 72 independent games. The result demonstrates improved
consistency survival, not true-state retention, posterior accuracy or stronger
play. The original ten histories reproduce the earlier control exactly:
13/30 depletions and 1,799 observations without recovery; checkpoint recovery
reduces those failures to 6/30 and processes 1,843 observations.

Reproduce:

```sh
.venv/bin/python benchmarks/replay_recovery.py \
  results/research-5001 results/research-v-reference-7001 \
  --repeats 3 --output results/checkpoint-replay-5001-7001.json
```

## Fresh games

To isolate recovery, both sides receive the shared terminal-check optimization.
The comparator uses the incumbent adaptive policy with checkpoint recovery
disabled; it is not an unmodified frozen executable. The pre-change source is
also preserved locally at `results/frozen-730421a`.

Seeds 9101–9102, both colors, 180 seconds plus 2 seconds per move, one-second
main search ceiling, 256-root target and one-million-position cap:

| Recovery-enabled candidate | Wins | Draws | Losses | Resource/protocol forfeits |
|---|---:|---:|---:|---:|
| Versus recovery-disabled adaptive incumbent | 0 | 0 | 4 | 0 |

All four losses were king-exposure losses. The first three games never needed
recovery. In the fourth, ten attempts failed to recover and five decisions used
the heuristic; the opponent also used its heuristic for five decisions. Across
all four games the candidate made 192 decisions, with a maximum complete
decision time of 2.657 seconds. At most 698,990 positions were stored across its
checkpoints.

Two paired seeds and asynchronous timed search do not identify a causal
strength difference. Copy overhead and changed search timing can affect play
even when recovery is never used. This trial gives **no evidence to promote
the recovery feature**; it remains disabled by default. The replay benefit
cannot be treated as a demonstrated playing-strength benefit.

```sh
.venv/bin/python benchmarks/reference_match.py \
  --candidate research --opponent research --recovery-checkpoints 2 \
  --pairs 2 --seed 9101 --seconds 1 --capacity 1000000 \
  --output results/recovery-v-incumbent-9101
```

## Short-clock check

Four games against MIT's capture baseline, seeds 9301–9302 in both colors,
two seconds initially plus 0.05 seconds per move, recovery enabled, requested
five-second search ceiling. All four were wins with no timeout, illegal move
or protocol forfeit. Across 27 decisions, the maximum complete decision time
was 0.0945 seconds and the minimum clock at a prompt was 1.576 seconds.

These were short games with at most 464 possible positions; they did not need
checkpoints or recovery. They validate the ordinary short-clock path, while
unit/integration tests exercise failed recovery deadlines, native transactions,
and resuming search after depletion.

## Validation and preserved results

Code commit `b2818d6` passed [both Linux CI jobs](https://github.com/joshcliu/fog-of-war/actions/runs/39467947455),
including native/Stockfish builds and all 54 upstream/project tests across those
jobs. All eight new matches completed without resource/protocol forfeits.
No new arena upload or activation was performed.

[`benchmarks/studies/checkpoint-recovery-2026-10-20.json`](../benchmarks/studies/checkpoint-recovery-2026-10-20.json)
preserves both full profiles, parity checks, all 72 replay-run records, the twelve
input histories, fresh-match configurations/source hashes, both players'
metrics and all eight fresh replays. No failed recovery, loss or tested setting
was omitted.

The supported improvement is the shared terminal-check optimization. Recovery
is an available experiment with better replay consistency but no demonstrated
competitive benefit. The next C++ port should target measured expansion and
evaluation-plumbing overhead while preserving the Python implementation for
behavioral comparisons.
