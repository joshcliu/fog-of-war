# Clock-aware belief updates at 524,288 boards

The original [retention fork study](submitted-v5-first-overflow.md) completed 96 games and encountered 32 first overflows. Ordinary 524k scored 9.5/32 and ordinary 262k scored 11.5/32. Both lost five of these continuations on time. Doubling retention turned three losses into wins and two into draws, but five wins and one draw became losses and another win became a draw. The study did not establish a strength gain from doubling alone. [Completed results](../results/sketch5-obscuro-overflow-fork-2026-11-19-v2/summary.json)

## Paired intervention

This experiment tests a different question on all of the same 32 positions. The seat that first overflows uses 524,288 retained boards in both continuations. Its opponent plays submitted Fogitos v5. We reconstruct both bots from their private observation streams and force the recorded moves. The Linux host forks both bots as the focal enumerator crosses four million distinct boards. Each continuation inherits the same live search trees, in-progress enumeration, sampling salt, game history, side to move and archived clock balances. The original binary did not serialize its trees, so the two new branches share one reconstruction. External Stockfish hash tables start cold in both arms.

Ordinary 524k finishes each update before choosing. Clock-aware 524k pauses at a bounded work unit. It saves the compatible boards found so far, its place among the parent boards and their legal children, and its progress converting to the retained sample. Later observations and actual own moves enter a FIFO queue. It resumes on its next turn. The slice is 1.2 seconds plus one fortieth of the remaining bank, capped at 5 seconds and reduced to leave 2 seconds on the clock when possible. Search keeps the submitted one-second main loop. Building or finishing a search can still overrun the bank.

While the full update lags, the bot propagates up to 256 already verified worlds through the private history. Only worlds that reached the current turn may enter search. Completed full layers can replenish those witnesses. With zero current witnesses the bot uses its private-observation fallback. A completed authoritative empty belief still counts as a failure. Logs record the source of each decision, slice duration, committed operations, resumes and queue depth.

[Protocol and hashes](../benchmarks/plans/sketch5-clocked-overflow-524-2026-11-19-v1.json) · [Candidate decision code](../benchmarks/clocked_overflow/decision.inc) · [Resumable enumeration](../benchmarks/clocked_overflow/layer.hpp)

## Results on all 32 archived forks

| Focal player | W–D–L | Points | Time losses | Empty-belief losses |
|---|---:|---:|---:|---:|
| Ordinary 524k | 9–3–20 | 10.5 | 4 | 6 |
| Clock-aware 524k | 8–1–23 | 8.5 | 0 | 3 |

The candidate turned five losses into wins. Five wins and three draws became losses, and another win became a draw. Four of the five new wins came from an opponent forfeit. In all four positions where the control flagged, the candidate still lost. The paired estimated change was −0.0625 points per game with a 95% bootstrap interval of [−0.265625, +0.140625]. This misses the registered confirmation criteria.

On 520 successful focal decisions after overflow, the new bot used the full current belief on 213, searched verified current witnesses on 187, and used the private fallback on 120. The full updater logged 281 resumes and 1,022 completed private operations. The last move in 11 of 20 on-board king losses used fallback. The median of each game's maximum backlog was 19 private operations. Successful move times had a 90th percentile of 7.3 seconds for the candidate and 14.8 for the control; timed-out moves have no completed move measurement.

In seed 1798511008 ordinary Black flagged. Clock-aware Black instead played e3f2 on fallback, allowing the white queen on c8 to capture its king on g8, and finished with 116.7 seconds left. A follow-up could spend extra time when the current witness pool is empty, prioritizing a few complete private histories for the current decision before widening older layers. Keep the resumable implementation experimental pending an independent strength result.

Fixed-work private-protocol checks passed for the frozen and staged players. A separate local small-cap ordered-state regression on the 32 archived private prefixes compared 684 completed operations across 6,634 forced slices. The remote scored games and controls stayed on Sketch5.

[Official paired summary](../results/sketch5-clocked-overflow-524-2026-11-19-v1/summary.json) · [Game ledger](../results/sketch5-clocked-overflow-524-2026-11-19-v1/completed.jsonl) · [Annotated example's trace](../results/sketch5-clocked-overflow-524-2026-11-19-v1/pairs/1798511008/clocked.json.gz) · [Recount and replay clock audit](../benchmarks/clocked_overflow/audit.py)
