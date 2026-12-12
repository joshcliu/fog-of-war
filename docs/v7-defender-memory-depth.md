# Remembering what the opponent saw

The experiment asks whether the faster belief updater can help Fogitos spend a second of search on a better forecast of the opponent's reply. Submitted v7 is the field benchmark. The four experimental seats use the fast updater, the 32-root tactical sampler with tree carry, the matched-depth sighting score, and a two-second search target under the same 180+2 clock. The control spends its extra time on ordinary search after sighting work. The search target tapers when the bank is low. [Registered protocol](../benchmarks/plans/sketch5-v7-defender-memory-depth-2026-11-24-v1.json)

| Arm | What the defender can remember | How the extra search is spent |
| --- | --- | --- |
| Ordinary | Sights available along the retained search path | Ordinary tree expansion and refinement |
| Memory | Longer compatible private histories when available | Ordinary tree expansion and refinement |
| Depth | Sights available along the retained search path | Explore a shared best reply and a credible alternative for both candidate moves |
| Both | Longer compatible private histories when available | The same paired reply search |

Memory keeps up to 64 weighted hypotheses from the preceding turn's search roots. It applies our actual move and enumerates possible legal responses, checking both against our incoming observations. Each surviving path records the sights the hypothetical opponent received and the move that opponent made. A path can extend a search root only when its endpoint and existing sight history agree. Distinct paths to the same board can survive. A fresh root can start a partial history explicitly labelled by ply. Opponent moves have a uniform proposal within each parent. The path weights approximate plausible histories. Keeping them current costs time and is charged to the experimental seat. [History update](../benchmarks/v7_defender_memory/history.inc)

For deeper replies, worlds with identical remembered sights, current view and legal moves share a defensive choice. For both of our leading moves, the worker expands the strongest estimated defense through our follow-up. It also explores a second defense when its group estimate lies within 0.06 of the best on the normalized scale. Normal play still selects a move from the solved strategy. We count a newly completed comparison only if both candidate lines are ready and this worker actually expanded at least one of them. [Defender policy](../benchmarks/v7_defender_memory/response.inc) · [Paired expansion](../benchmarks/v7_defender_memory/deepen.inc)

## Private replay diagnostic

On 24 real decisions replayed on the Mac, older histories extended 81 of 85 completed sampled board comparisons across 19 decisions. Ten board comparisons had multiple older histories. On those same weighted panels the longer history changed the defender's highest-valued reply on zero decisions and changed the price of revealing information on zero decisions. This comparison measures what the additional history contributed on an identical panel. The depth worker completed new paired continuations on 15 decisions, with 62 newly completed comparisons. These counts measure search behavior. Each replay stops at the decision and supplies no game outcome label. Native transition, timeout, conditional weight and shared-defense checks passed. [Per-decision results](../results/local-v7-defender-memory-depth-replay-2026-11-24-v1.json) · [Native checks](../benchmarks/v7_defender_memory/contract.cpp)

The sealed Linux runner repeats the diagnostic once. Memory needs two decisions with extended history and one with changed advice or information price. Depth needs two decisions with newly completed comparisons. Each qualifying treatment plays 20 fresh openings as both colors against submitted v7. Ordinary extra search and submitted v7 face the same opponent in the same seats. One qualifying idea schedules 120 games and both schedule 200, including their combination. Results include paired opening-level intervals. [Linux protocol](../benchmarks/plans/sketch5-v7-only-defender-2026-11-24-v1.json) · [Sketch5 dispatch state](../results/local-dispatch/sketch5-v8-v7-only-2026-11-24-v1/state.json)


## Sketch5 diagnostic and match recovery

On Linux, memory extended 17 of the 24 decisions. It changed the preferred defense or sighting price on zero. Deeper reply search completed new paired continuations on 14 decisions and qualified for matches. The joint runner then requested six startup permits during its first parity check. The experiment had provisioned one. It stopped before any match started. [Linux diagnostic](../results/sketch5-v7-only-defender-2026-11-24-v1/private-diagnostics.json)

The standalone runner uses the existing single permit and verifies the original Linux executable and diagnostic by hash. It queues behind the joint run and repeats the parity check before playing the original 20 openings in both colors. Deeper reply search, ordinary extra search and the v7 control play 40 games each against frozen submitted v7. [Recovery protocol](../benchmarks/plans/sketch5-v7-only-defender-resume-2026-11-24-v1.json) · [Dispatch status](../results/local-dispatch/sketch5-v7-only-defender-resume-2026-11-24-v1/state.json)
