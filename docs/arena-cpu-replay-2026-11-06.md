# Controlled compute diagnostic on Foggy Fischer histories

The local parent won all 16 weak-control games, while deployed v3 scored 0.5/6
against Foggy Fischer v4 in the saved arena survey. Matching initial private
inputs also showed longer Black opening times in the arena. These observations
motivate a compute diagnostic; they do not identify the cause of the losses.

[Protocol](../benchmarks/plans/macos-arena-cpu-replay-2026-11-06-v1.json) fixes
three development contexts before execution: Black's opening in `klu5y3u2`,
Black before its rook loss to a visible pawn at ply 74 in that game, and White
before its queen loss to a hidden rook at ply 41 in `nz9qz40z`.

The preparer strips referee boards and opponent actions. It follows each private
history with the qualified Mac combined/EP parent at the historical clocks,
records its proposals, then forces the recorded own actions for subsequent
observations. Before the target decision it gives belief maintenance one
ordinary second and saves the available current-endpoint boards. Missing support
is reported; it is never replaced with truth or a newly selected case.

Paired decisions use exactly the same saved boards, observations, clocks and
fresh sampling seed. One runs normally. The other receives one third of the
scheduled time through 20 ms running / 40 ms suspended intervals applied to the
entire owned bot process group, including Stockfish. Its wall-clock deadlines
continue during suspension. Two fixed-work parity seeds must first produce
identical controller fingerprints, after the pause mechanism passes a
deterministic CPU-work calibration.

The two fresh full-turn seed pairs per context record completed solver work,
tree-capacity versus time stops, final policy/move and guard completion. Arm
order alternates. All tests use the exclusive local compute slot and six-GiB
watchdog; the existing Linux study and frozen artifacts remain unchanged.

This isolates decision-time sensitivity **conditional on reconstructed support**.
It does not reproduce the original arena RNG, native tree or evaluator cache.
Trial controllers use a fresh evaluator, restore the prior root value, and
re-root on the captured pool; its original coverage is saved separately. It is
also not an emulation of gVisor or arena hardware. A changed move does not by
itself mean a worse move. No strength games or release changes follow
automatically. Every failure and unavailable context stays in the report.

## Stopped diagnostic: measured results

The CPU-work calibration passed: identical output, 3.51 times wall duration
under the nominal one-third schedule, and 1.26 times CPU duration. Scheduling
jitter and CPU frequency mean this is not an exact threefold hardware slowdown.
Both eight-iteration controller parity pairs matched exactly before normal-turn
probes began.

All three histories produced support. The opening had 20 exact worlds; the
rook-loss context had four retained worlds after earlier pruning; the queen-loss
context had 31,214 exact worlds. Post-decision truth auditing found the actual
piece placement in each pool. This does not recover the original arena belief
or prove every stored world's probability. Warmup proposals matched recorded
actions on 18/36 Black turns and 11/20 White turns; subsequent observations
always followed the recorded own action as declared.

| Context | Normal scheduling | One-third scheduling | Decision result |
| --- | --- | --- | --- |
| Black opening, seed 71920101 | 416 iterations, 0.197 s | 416 iterations, 0.633 s | Both d5; tree-capacity stop |
| Black opening, seed 71920102 | 608 iterations, 0.225 s | 608 iterations, 0.697 s | Both d5; tree-capacity stop |
| Before Rxa5, seed 71920101 | 136,896 iterations | 40,736 iterations | Both bxc6; complete guards |
| Before Rxa5, seed 71920102 | 148,512 iterations | 53,728 iterations | Both bxc6; complete guards |
| Before Qe1, seed 71920101 | 768 iterations, 1.953 s | 768 iterations, 4.177 s | Both Re1; slowed guard interrupted |

The final slowed decision recorded `whole-turn commit deadline` and returned
`search_checkpoint`, retaining the legal `d1e1` move. Its completed material
guard took 2.906 seconds, versus 0.869 in the paired normal decision; the following
catastrophe guard did not finish. Both searches had the same 7,848-node tree and
same sampled roots. The independent king scan completed. There was no evaluator
restart, illegal action or bot crash. The 4.177-second turn was 16 ms above its
4.161-second nominal allowance, within the registered 120 ms scheduling bound.

The runner nevertheless **stopped exactly as registered**, because its integrity
gate rejects every non-null controller error, including this caught deadline.
Ten target decisions were attempted: nine passed all assertions and one failed
that gate. The last two decisions were not attempted. Preserve this failed
cohort; it is not a completed passing diagnostic and must not be silently resumed.
All owned worker/evaluator groups were verified gone after termination.

The four passing pairs plus the saved deadline-stopped pair show no changed
move. They demonstrate reduced solver iterations or incomplete guard work under
reduced scheduling, not a demonstrated strength loss. In particular, neither
speed reproduced the arena's Rxa5 blunder. The original Rxa5 took 2.604 seconds
with 117.312 seconds on the clock, below this controller's 3.746-second allowance;
the archived timing does not implicate a whole-turn timeout for that move.

Evidence: `results/macos-arena-cpu-replay-2026-11-06-v1/` contains all attempts,
`stopped-diagnostic-review.json`, and `postdecision-arena-audit.json`. Source and
protocol remain pinned. The separate Linux catastrophe-shortcut study continues
unchanged; this mechanism evidence does not select or promote it. The useful
next comparison is its guard completion under controlled compute and a separate
Linux-artifact replay, after the current source owner finishes. Any new diagnostic
must explicitly distinguish a valid caught deadline from an integrity error,
use new seeds/output, and retain the V1 stop as evidence.
