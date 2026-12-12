# Why RC19's fixed-work check stopped on White turn 31

The sealed 24-position study stopped during its fourth paired replay. The first three pairs passed. At the first mismatch in seed 201, both arms held 100,000 boards, sampled 128 fresh roots, carried zero roots, expanded 136 nodes, valued 2,000 belief parents, made 44,243 cumulative Stockfish calls and selected d1c1. The historical move replayed for both was b2c1. The stock-path and enabled pre-solve hashes differed. On turn 32 their trees already carried 28 versus zero old roots. The original receipt only saved a combined fingerprint at turn 31. No on-path or off-path cap evictions occurred through turn 34, so no previous root could have qualified for reuse before this divergence.

A separately named one-lane diagnostic replayed the exact same private prefix up to turn 31 six times. It recorded 15 component fingerprints, per-view transient capacities and trim counts, full ordered belief/weight fingerprints, and cache hits. All six reported zero hits. No terminal match or extra target enrollment ran. [Original failed pair](../../../../results/arena-route/rc19-transition-reuse-feasibility-20261202-v1/stock-201-white-0.json) · [Diagnosis receipts](../../../../results/arena-route/rc19-failed-prefix-diagnosis-20261202-v1/analysis.json)

| Mode | Replays | Turn 31 aggregate hash |
| --- | ---: | --- |
| Production cap clock, geometry disabled | 2 | 13455297096299344243 |
| Production cap clock, geometry enabled | 2 | 13455297096299344243 |
| Capacity calculated from the recorded start bank, disabled | 1 | 17645845705764424835 |
| Capacity calculated from the recorded start bank, enabled | 1 | 17645845705764424835 |

Within each cap treatment all 15 fields matched throughout the 31-turn prefix. The four ordinary replays matched every original enabled-arm aggregate hash, including the two replays with reuse disabled. The original disabled hash of 5185879332300408459 was not reproduced. Its precise first differing field is therefore unknown.

The cap ablation isolates a concrete source of unequal work. RC12c calculates each observation's transient capacity as 14,000 times the remaining bank, bounded by engine settings. Its second observation includes the wall time consumed processing the first. On turn 30 both cap treatments entered the second observation with the same ordered board hash. Their capacities were 986,568 (first disabled repeat) and 987,291 (start bank). Both trimmed twice. Their final 100,000-board pools, weights, sampled root boards and group priors differed. At turn 31 the pool, roots, private identity assignments, child boards, values and group priors still differed. Both still chose d1c1. This is direct evidence that the benchmark changed solver inputs with scheduling even at fixed search iterations. The exact capacities from the original failed pair were not recorded.

Before another timing study, record the capacity for every private observation in a reference replay, then supply that exact sequence to both arms. Verify per-view ordered board and weight digests before testing the cache. Keep the production cap calculation unchanged in deployment. A fresh protocol and immutable study ID are required to restart a comparison. This postmortem supplies no speed or strength estimate and did not resume the failed study. [Restricted diagnostic](diagnose.py) · [Component fingerprints](fields.hpp)
