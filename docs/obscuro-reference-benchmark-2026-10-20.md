# Obscuro reference: first benchmark

The independent reference scored **5 wins, 0 draws, 5 losses** against our earlier
particle/heuristic bot. All five losses were time forfeits. This is a 50% score
with a very broad paired bootstrap 95% interval of **20–80%**. It does not establish
an improvement over the old bot or reproduce the authors' playing strength.

The search mechanisms are implemented and tested, but the Python reference is
not yet a dependable competitive baseline. Full-position enumeration is the
largest observed runtime bottleneck. Do not report victories over this program
as victories over the authors' Obscuro.

## Configuration and provenance

- Frozen algorithm: commit `10df818`, branch `obscuro-reference`.
- Comparator: unchanged `agent/` from `f1c2515` (256-particle, one-step heuristic).
- Five fresh seeds, 3001–3005, each played in both colors; ten games total.
- Official, unmodified MIT subprocess referee; each side received 180 seconds
  plus 2 seconds per move, with a 1,000-ply limit.
- Reference: at least 256 actual-infoset search roots when available; all possible
  positions retained up to an explicit one-million-position failure threshold.
- Main solver/expansion budget: **1 second**, plus root construction and a 10%
  solver settling period. This is not the paper's five-second experiment setting.
- Official Stockfish 14, default NNUE, depth-one MultiPV, two single-threaded
  evaluator processes. Source, network and binary hashes are in the saved data.
- Local macOS ARM64 / Python 3.14. Timed asynchronous search is not bitwise
  repeatable from a seed alone. The local runner has no arena memory/CPU limits
  and permits off-turn observation processing; arena timing is stricter.

The run began before the implementation commit was created, so its recorded
launch HEAD is `f1c2515` with a dirty tree. Every recorded agent, reference and
benchmark source hash was checked afterward and matches the frozen files in
`10df818`. Algorithm files remained unchanged throughout the run.

Command:

```sh
.venv/bin/python benchmarks/reference_match.py \
  --pairs 5 --seed 3001 --seconds 1 --worlds 256 \
  --base-time 180 --increment 2 --output results/reference-study-3001
```

## Results

All outcomes below are from the reference's perspective.

| Seed | White result | Black result |
|---|---|---|
| 3001 | Win, king capturable, 22 plies | Win, king capturable, 51 plies |
| 3002 | Loss, time forfeit, 34 plies | Loss, time forfeit, 47 plies |
| 3003 | Loss, time forfeit, 24 plies | Win, king capturable, 25 plies |
| 3004 | Win, king capturable, 20 plies | Loss, time forfeit, 33 plies |
| 3005 | Win, king capturable, 20 plies | Loss, time forfeit, 19 plies |

No illegal moves, startup failures or capacity exceptions were observed in this
run. Time forfeits are included in the score. We do not discard them or report a
conditional “100% win rate” from the games that ended normally. The harness exits
with status 1 when any game fails; this run's nonzero exit correctly signals the
five recorded timeouts, not a missing result.

The complete run took about 19.8 minutes. Diagnostic runs with fewer roots and a
shortened clock were used before freezing the code and are not part of this set.

## What the instrumentation shows

There are 145 completed reference decisions in the logs. Metrics for unfinished
work on a forfeited turn are absent, so these timings understate total costs.

| Metric | Mean | Maximum |
|---|---:|---:|
| Possible positions after filtering | 21,654 | 753,897 |
| Position update time per completed decision | 3.31 s | 102.28 s |
| Root construction time | 0.77 s | 3.53 s |
| Construction + search + settling time | 1.87 s | 4.63 s |
| Search information sets | 33.2 | 64 |
| Carried root histories | 92.1 | 517 |
| Carried histories outside our actual infoset | 39.0 | 322 |

Off-path roots were present in 69 of 145 decisions. Seven decisions used a mixed
final strategy. Root counts always met the configured minimum or exhausted the
possible-position set. Forty-three child-evaluation fallbacks were recorded for
FoW castling moves omitted by orthodox Stockfish's parent MultiPV result.

These traces confirm that the new program exercises retained subgames and mixed
strategies. They are not evidence that the approximation matches the authors'
implementation. In particular, the small search information-set counts show why
this Python implementation should not be equated with the published system.

## Validation and next research gate

`make check` passed all 38 tests, two heuristic subprocess games and two games
using the extracted submission ZIP. The ZIP checksum is unchanged. The new tests
include Kuhn poker's known value and an independently enumerated best-response
gap, shared information sets, counterfactual gifts, off-path carryover, observation
history, purification, evaluator behavior and protocol handling for both colors.
[Linux CI](https://github.com/joshcliu/fog-of-war/actions/runs/39372913675) also built
Stockfish from the pinned source and passed its native integration tests.

Before using this reference to support claims about strategic improvements:

1. Accelerate full-position enumeration while checking successor sets against the
   Python implementation and official referee; do not replace it silently with particles.
2. Resolve the historical-repetition and reconstruction conventions listed in the
   [fidelity audit](obscuro-fidelity.md), and independently review subgame carryover.
3. Repeat larger paired studies with fixed resources, unfamiliar opponents and
   separate search-budget experiments, including the paper's five-second setting.

No candidate was uploaded or activated. The saved study contains source hashes,
per-move metrics and every played move for all ten games:
[tracked data](../benchmarks/studies/obscuro-reference-2026-10-20.json).
Full referee replays remain in the local ignored `results/reference-study-3001/`
directory. The [fidelity audit](obscuro-fidelity.md) explains the implementation
and the remaining gaps relative to [the paper](https://arxiv.org/html/2506.01242v2).
