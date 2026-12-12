# Local belief recovery: checkpoint replay and a small emergency search

The new prototype can restore usable, history-compatible boards after the main
pool empties. It is not reliable enough to promote: its six-history evaluation
gate failed. A separate one-second search diagnostic also exposed a regression
in the proposed confidence guard. These are Mac mechanism results, not games or
Linux strength scores. All production defaults and pending Linux protocols remain
unchanged; no remote job, automation, upload or publication was started.

## What the papers contribute

- [POMCP, Silver and Veness (2010), Section 3.2](https://proceedings.neurips.cc/paper_files/paper/2010/file/edfbe1afcf9246bb0d40eb4d8027d90f-Paper.pdf)
  explicitly discusses particle deprivation and reinvigoration. Its example of
  perturbing particles is not directly safe for our deterministic observations:
  moving a hidden piece can contradict an earlier sighting or capture.
- [The first RBC competition report, Table 1](https://proceedings.mlr.press/v123/gardner20a/gardner20a.pdf)
  describes wbernar5 rebuilding its potential states by re-simulating from a
  checkpoint when its tracked states are eliminated. Checkpoint recovery itself
  is therefore prior art, not a novelty claim for this project.
- [DSMCP / Penumbra, Algorithm 4 and Section 5](https://arxiv.org/html/2110.01810)
  tracks possible world states separately from sampled opponent information
  states and uses new observations to filter past beliefs. Its singleton-particle
  fallback still draws from possible world states; it does not solve losing that
  underlying support. Our bounded checkpoint cursor is an engineering adaptation,
  not a reproduction of DSMCP's learned, second-order belief planner.
- [Kriegspiel MCTS, Ciancarini and Favini (2009)](https://www.ijcai.org/Proceedings/09/Papers/086.pdf)
  distinguishes explicit states from abstract metapositions and emphasizes that
  hidden-piece information ages. This supports keeping compact information as
  constraints, rather than treating a last-seen board as the current board.

The useful design is to preserve **evidence plus a way to reconstruct witnesses**.
An abstract board can constrain reconstruction; an old checkpoint cannot be
searched as though it were current. Every intervening private observation and
recorded own move must first be applied.

## Implemented experiment

Code: `benchmarks/misty_checkpoint_replay/recovery.py`, `probe.py`, `run.py`.
Protocol: `benchmarks/plans/macos-misty-checkpoint-replay-2026-11-03-v1.json`.
Evidence: `results/macos-misty-checkpoint-replay-2026-11-03-v1`.

The shared main tracker receives the authentic private wire stream and own moves
in order, with its ordinary one-second maximum update allowance. At four-ply
intervals it archives up to 1,024 current compatible states. It retains sixteen
archives plus the known initial position, with full FEN counters/rights/EP and a
private-prefix digest. No actual hidden board is provided to these routines.

On an empty main pool, recovery walks checkpoints from recent to old. Each cursor
receives the entire **already known** observation suffix before enumeration. The
existing native scheduler can follow a branch to the present without materializing
every intermediate layer. It retains at most 8,192 pending states and outputs;
this remains approximate. One arm restarts that ladder each turn. The other keeps
the cursor, including its unexamined move offsets, and appends new observations.

Both arms have the same ceiling: one second or 20% of the adaptive turn budget,
whichever is smaller, while reserving one second for search. Eight calls without
a first witness stop the recovery episode. Once recovered, ordinary updates can
continue within the same cap. Neither arm modifies the shared main tracker.

The histories use recorded own clocks and actions. The reserved search second is
charged in the accounting but not executed in this first study. Thus these are
sequential private-history simulations, not full controller games or alternative
game outcomes. The two development histories and six evaluation histories were
fixed before execution. All were previously reviewed; the evaluation set is not
a pristine statistical holdout, and selection was conditional on historical
emergency use. Mac timing/seeds caused some Linux failures not to recur.

## Completed results

| History | Split | Empty main decisions | Restart rescues | Persistent rescues |
| --- | --- | ---: | ---: | ---: |
| 1643105 White | Development | 11 | 11 | 11 |
| 1642109 White | Development | 0 | 0 | 0 |
| 1642103 Black | Evaluation | 0 | 0 | 0 |
| 1642105 White | Evaluation | 0 | 0 | 0 |
| 1642106 Black | Evaluation | 11 | 0 | 0 |
| 1642107 Black | Evaluation | 2 | 0 | 0 |
| 1642110 White | Evaluation | 0 | 0 | 0 |
| 1643102 Black | Evaluation | 8 | 0 | 7 |

Across 212 decisions, persistence supplied witnesses for 18 of 32 empty-main
decisions; restart supplied 11. The evaluation-only result is **7/21 versus
0/21**, in one of three histories where the Mac main tracker actually emptied.
The gate required two of six evaluation histories to recover; **it failed**.
All five regression checks and eight history processes passed their integrity
checks. Total process time was about 86.5 seconds; peak sampled RSS was 247 MB.
Maximum simulated turn cost, including the one-second search reserve, was 2.948s
and at most 64.8% of its supplied adaptive allowance.

In development history 1643105 White, recovery walked back from ply 38 to the
ply-16 archive. It obtained 21 compatible current boards in about 240ms and
continued supplying boards through ply 58. Persistent recovery used 0.270s total,
versus 2.665s for repeated restart. This is primarily avoided recomputation.

In evaluation history 1643102 Black, the first call reached the ply-9 checkpoint
but ran out of its 937ms allowance at ply 31. Preserving that work allowed a
current board to appear after another 154ms at ply 33. It remained usable through
seven consecutive decisions. Restart kept spending its allowance before reaching
the answer. The first three recovered singleton boards matched the actual piece
placement in a **subsequent referee audit**; no actual board was used to find them.

The failed histories remain instructive. In 1642106 Black, recovery exhausted all
retained checkpoint paths, including the initial-position cursor, after that
cursor had truncated. This does not mean the true information set was empty.
In 1642107 Black, work was still unfinished at the recorded game ending. These
are different failure modes: lost support versus insufficient time to catch up.

## Does a recovered set support useful decisions?

`macos-misty-recovered-microsearch-2026-11-03-v1` tested three explicitly selected
positions with the ordinary Misty solver, anytime policy retention, private
emergency scorer and proposed evidence guard. Inputs were certified recovered
roots; at most 32 were searched. All three returned current legal searched moves
in **0.902–0.961s**. These are cold single-decision probes, not a complete recovery
controller. The third position was selected because its visible emergency move
had positive modeled king risk.

That position, 1643102 Black at ply 39, exposes a real weakness. The recovered set
contained 28 boards. `Ka3-b2` loses the king immediately in three; `d6-d5` does not
in any. The post-decision referee audit confirms that `Ka3-b2` is immediately
losing and `d6-d5` survives that attack in the actual position. This is not a
claim that Black can win the subsequent game.

Both original Misty guards proposed `d6-d5`. Our confidence gate rejected both
proposals: the small sample did not satisfy its 99% interval/lower-risk threshold.
The final searched choice remained `Ka3-b2`. Treating correlated, pruned worlds
as IID observations does not make those intervals calibrated probabilities.
Recovery alone does not repair this decision policy.

An **offline, uninstalled prototype**, `tactical.py`, makes the distinction
explicit. For a fully scanned, complete recovered subset of at most 64 worlds,
it prefers a zero-immediate-loss action within the existing 0.2 value band when
the chosen action has positive risk. It preserves visible king captures and
rejects stale, uncertified or incomplete scans. It makes a conservative choice
over the represented subset, not a confidence claim about reality.

On the same three frozen tables it leaves the first two moves unchanged and
changes `Ka3-b2` to `d6-d5` (value -0.8682 to -0.9143). That is **known-example
development fitting**, not independent validation. Its protocol and result are
`macos-misty-recovery-tactical-replay-2026-11-03-v1`. It is not installed in the
playing controller or the queued Linux cohort.

## Relation to the four repair directions

1. **Small emergency policy:** the earlier visible-only scorer is cheap and
   always usable; recovered witnesses can now sometimes support a normal small
   search as well. The latter contains hidden-threat information the former lacks.
2. **Selective guards:** the earlier gate prevents some weak overrides but is too
   restrictive in the demonstrated small-recovery case. Test subset-based
   tactical protection independently; do not globally lower a threshold from one
   losing example.
3. **Belief exhaustion:** persistent checkpoint replay repairs some natural
   depletion episodes, but its own retention cap can still discard necessary
   paths. The failed efficacy gate is preserved.
4. **Adaptive/anytime computation:** these results support retaining work across
   deadlines. More seconds spent restarting the same reconstruction were wasted
   in the clearest evaluation example. Existing anytime search also produced a
   completed policy in all three one-second search probes.

The next bounded recovery hypothesis should preserve sibling continuations in a
strict depth-first replay stack instead of hash-pruning the recovery frontier.
First instrument continuation loss and test fixed small cases for exhaustive
parity. Then compare time to first current witness on fresh preselected histories
under the same cap. It may trade memory failure for long backtracking, so the
deadline and progress checks matter. This experiment is proposed, not launched.

Before any live integration, preserve inherited approximation metadata: the
microsearch's fresh cursor reports `exact` relative to its supplied initial
subset, not the entire information set. The result explicitly marks it as
`recoveredRootsAreSampleNotPosterior`; a production handoff must carry that
qualification into controller telemetry and guard decisions.

## Audit notes

All inference/search processes acquired `compute_slot`, ran sequentially at nice
10, and used the pinned Mac runtime with a 6 GiB process-tree watchdog. No native
source, binary or Stockfish artifact changed. Source/input hashes and raw logs
are preserved. The standalone 75ms post-decision geometry audit requested nice
10, but the sandbox denied `setpriority`; it ran at inherited priority. That
administrative deviation is recorded and contributes no performance comparison.
The later deterministic tactical checks ran with escalated permission so nice
10 applied. None of these studies changes the incumbent or establishes strength.
