# Authentic private-history continuation pilot V1

This is a mechanism/data-collection pilot, not a strength screen or model fit.
Question: can frozen private-information policies generate reproducible,
properly isolated continuation data for comparing root action-value predictions?

Select the first own decision at or after ply24 in both colors of discovery
versus-v5 pairs01–04, without conditioning on outcomes. Preserve a missing
eligible parent instead of replacing it. Select its played action and the
largest recorded private action value among other actions (UCI lexical tie
break), before continuations. The JSON plan freezes all eight cases, both full
private transcript hashes, complete action-value tables and source hashes.

Each case uses two fresh paired continuation seeds, two actions each, hence32
rollouts. A seed is shared across the two branches, with black seed+10000.
Seeds89110001+100*i+j are rollout seeds;89100001+i are qualification seeds.
All branches and both colors remain grouped with the original pair/family in
any future data split. These development parents cannot become held-out tests.

Both continuations use the frozen Linux Fogitos v5 payload and its unchanged
launch/configuration/Controller.play/native/Stockfish chain. A new private JSON
adapter replaces only the launcher's wire loop, allowing historical own moves
to be supplied. Each actor is a separate process. Inputs contain only its own
observations, own actions, side, seed, clocks and protocol controls. No replay
path, full board or opponent action is supplied. This is interface isolation,
not an operating-system filesystem sandbox. Record every input and response.

Reconstruct from the initial position using genuine chronological observations
and recorded own moves. Complete every prefix belief transition under a120s
total reconstruction budget, recording sizes/digests; failure stops review.
This off-clock cold reconstruction deliberately differs from the original live
search/cache/partially processed belief and is not advertised as an exact resume.
Referee-only history restores board, stack, halfmove and repetition counters.
Assert all prefix observations and own actions agree with the recorded wire,
and all active-player legal actions agree at the branch and every later move.

Qualification reconstructs each pair of actors twice. The active player runs
exactly16 search iterations (or a frozen book decision), with the normal5s
upper allowance and no interruptions, guard incompleteness or errors permitted.
Same-seed reconstruction digests, supports, roots, iteration count and move must
agree. Both actors must have distinct PIDs. Explicit repetition, halfmove and
king-capturable fixtures must pass. All eight qualifications precede rollouts.

Rollouts use normal v5 search settings, not the16-iteration qualification
override. Restore both observed clocks from the180+2 parent game. Force the
chosen branch at zero decision cost, add the ordinary2s increment, and then
charge each actor's full play-RPC wall time. Observation messages only queue;
private parsing/belief work occurs within the following charged play call.
Construction and historical reconstruction are off-clock and measured equally
on both branches. Use exact course outcomes and a maximum absolute ply256.
Cap outcomes are censored (`*`), never draws for learning. Clock/process/protocol
failures are reliability failures, not silently filtered strategic outcomes.

Sketch5 only: up to32 independent four-logical-CPU/two-physical-core NUMA-local
lanes, a single parent compute/source owner,32GiB host reserve and12GiB memory
admission per game. Each process has a6GiB virtual limit. At most two concurrent
initializations,15s response limit,300s pre-start queue; unchanged internal13s
Stockfish startup. Qualification worker cap900s; rollout cap2400s. Record
affinities, load, wall/clock usage and all hashes. CPU-heavy Stockfish/native
work needs no GPU. Reduce lanes if memory capacity requires; no old host-load
threshold or exact-arena-equivalence claim.

On any integrity/infrastructure failure, stop new admissions and preserve all
already launched work; no retry, seed replacement or output overwrite. Complete
all cases only if qualification passes. The gate is clean reconstruction,
isolation, rules, clocks and provenance for every attempted result. No minimum
favorable branch score: contradictions and null results are useful evidence.
Afterward independently audit sealed RPC streams and replay outcomes. Compare
values/outcomes descriptively, with paired seeds, censoring and small sample
limitations. A single actual-world outcome under v5 is not an optimal-adversary
value or a label for every hypothetical world. No training, integration,
promotion, arena upload or automatic strength game follows this pilot.
