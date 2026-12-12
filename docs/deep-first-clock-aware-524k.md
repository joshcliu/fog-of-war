# Does searching a few current boards prevent losses after overflow?

Both players under study keep 524,288 boards after their first four-million-board overflow. Each plays the same submitted Fogitos v5 opponent from each of the 32 archived first-overflow positions. The two continuations inherit the same newly reconstructed native search trees, private histories, enumeration cursor, sampling state, board and archived clocks. The original games saved their actions and clocks but did not serialize the original search trees. Wall-clock search can diverge between two runs even when their inputs start identical.

The existing clock-aware bot advances the full belief one observation or own move at a time. It also keeps a small set of boards that it can search while the full update lags. The challenger changes what happens when that small set has no board verified through the latest observation. With at least ten seconds on its clock, it takes up to one second from the existing belief-update slice. It traverses candidate histories depth-first from the last fully committed belief and tries to produce up to 32 distinct current boards from separate parents. Each hidden move must be legal, and each board must match every intervening private observation and actual own move. It resumes the broad update with the remaining slice. Both versions keep the same clock guard, search budget, search tree and 256-root target. A completely exhausted authoritative belief can still end a game.

The primary outcome is the change in points on the 32 paired positions. The mechanism check counts fallback moves over all successful decisions by the player under study, switches to verified search, and time or empty-belief forfeits. A favorable flip can also arise from timed search variation or an opponent forfeit. For that reason the replay audit records whether depth-first had activated when the two lines first diverged. These are familiar overflow positions selected from v5 self-play.

[Preregistered comparison](../benchmarks/plans/sketch5-deep-first-clock524-2026-11-19-v1.json) · [Depth-first cursor](../benchmarks/deep_clocked_overflow/deep.hpp) · [Clock allocation](../benchmarks/deep_clocked_overflow/schedule.inc) · [Previous clock-aware results](clock-aware-524-overflow.md)

## Results on Sketch5

All 32 forks finished both continuations. We replayed all 64 games through the referee, checked both clocks, and recounted the choices made after overflow. The native private-history fixture matched exhaustive enumeration across an interrupted path and an appended observation. Fixed-work decisions matched the pinned clock-aware executable.

| Focal player | Wins–draws–losses | Points | Fallback moves / successful moves | Time forfeits | Empty-belief forfeits |
|---|---:|---:|---:|---:|---:|
| Current clock-aware 524k | 4–1–27 | 4.5/32 | 140/588 (23.8%) | 0 | 5 |
| Deep-first, then wide | 8–2–22 | 9/32 | 67/715 (9.4%) | 0 | 7 |

The change in fallback rate was −14.4 percentage points, with a paired 95% bootstrap interval of −24.2 to −5.5. Deep-first attempted recovery on 107 decisions across 26 positions. It found at least one current board on 40 decisions and searched the recovered boards immediately on 34 decisions across 19 positions. Six other successful recoveries were followed by a complete full update within the original slice. Each arm's move denominator reflects its own game lengths. Final king losses following a fallback fell from nine to five.

Seven control losses became wins, and two became draws. Three control wins and one draw became losses. Deep-first gained 4.5 points overall, or 0.141 per fork, with a paired 95% bootstrap interval from −0.063 to +0.328. Four deep-first wins came from opponent time forfeits. Of the 22 forks where the challenger made fewer fallback moves, it gained six points in total. That comparison is descriptive, since a shorter or different game also changes its number of fallback opportunities.

## What the replays establish

- On seed **1798511020**, both games followed the same moves up to White's turn at ply 22. The control played f3d4 from fallback. Deep-first recovered 32 boards, searched them, and played e3d4. It eliminated all six of the control's fallback moves. Both versions eventually forfeited when the full belief emptied. [Paired replay folder](../results/sketch5-deep-first-clock524-2026-11-19-v1/pairs/1798511020)
- On seed **1798511069**, Black went from eight fallbacks and an empty-belief loss to zero fallbacks and an on-board win. However, the branches first chose different moves on ply 35. Deep-first searched its first recovered boards on ply 45. This win illustrates both a plausible benefit and the difficulty of isolating it from timed-search variation. [Paired replay folder](../results/sketch5-deep-first-clock524-2026-11-19-v1/pairs/1798511069)
- In **all nine improved outcomes**, the two branches had already played different moves before the first depth-first attempt. Four of the 32 pairs first diverged after recovery had activated. All four had the same final result in both arms. In three of those four, the first different decision itself used freshly recovered boards in place of fallback.

The scheduler reliably supplies current boards more often. Its point interval includes zero, and full-belief forfeits increased, so it misses the registered advancement rule. A more direct follow-up would fork immediately before an otherwise unavoidable fallback, keep the earlier play identical, and repeat both continuations from that decision. Fresh full games would test whether any gain transfers beyond the familiar overflow positions.

[Official paired summary](../results/sketch5-deep-first-clock524-2026-11-19-v1/summary.json) · [Audited per-fork transitions and first differences](../results/local-deep-first-clock524-audit-2026-11-19-v1.json) · [Raw replay recount](../benchmarks/deep_clocked_overflow/audit.py)
