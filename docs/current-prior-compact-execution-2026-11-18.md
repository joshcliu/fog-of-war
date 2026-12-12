# Frozen Current policy: equivalent compact encoding

Registered implementation study, November 18. Protocol:
`benchmarks/plans/sketch5-current-prior-compact-2026-11-18-v1.json`.

The prior cohort failed inference-quality gates and remains closed. This study
changes only the cost of computing its two frozen opponent models. Current uses
the first20 input planes; historical menu generation and14 memory planes are
irrelevant to those models. A private tracker reconstructs own castling rights,
the last two views and own last move, then generates the current legal menu.
Only model evaluations are shared; histories and path probabilities are separate.
A4096-entry sufficient-input LRU and4096-entry exact-private-prefix shortcut
replace the old4096-entry whole-history cache. This uses extra bounded memory,
reported alongside throughput. Both frozen neural checkpoints remain unchanged.

Qualification requires exact first20 planes, action tensors/descriptors/masks,
probabilities, completed paths and log targets against the original encoder.
Fixtures cover both perspectives, en passant, capture, castling, capacity-one
cache eviction, interrupted execution, hidden-input redaction and two distinct
legal paths with identical Current inputs. Every new selected path is checked
by independent Python replay and the original private-stream model scorer.
Then all16 existing late references undergo two fixed-work sweeps per model
and implementation, with rotated order and cold caches. Model load and reference
preparation are excluded equally. Median speedup must reach1.5x for EACH model.
A failure ends the study without timed forecasts.

If qualification passes, all16 cases run four chains for each of uniform,
old model1, old model2, compact model1 and compact model2:320 chains. Each has
three seconds,16 particles,512 rules-cache entries and50ms resumable slices.
Fresh seeds are in the protocol. Both implementations of each model use the
same seeds and target. Rotate five-arm order by case/chain on the same lane.
All private outputs are sealed before loading the true replay for metrics.

The roster is unchanged from the failed learned PGAS cohort:16 of40 archived
ply48 queries for which ANY earlier fixed-work arm produced a complete history.
The24 omitted cases, source arms and common initial histories remain explicit.
These are consumed development data and biased warm starts, not held-out tests.
Family-balanced metrics average12 independent game/opponent families. Immediate
own-move risk applies only to the seven White-to-act queries; it has very few
positive events and cannot alone establish tactical reliability.

Both compact models must complete more sweeps and improve hidden-piece Brier
versus their old-encoder arm, improve it at least5% versus uniform, and avoid
regression in occupied/empty squares, king, immediate risk and missed exposures.
Every chain must complete a sweep. Allow200ms total clock overshoot and at most
100ms per indivisible operation. Record every failure; no trace reroll or relaxed
gate. Passing supports another integration test, not automatic games or promotion.

Use up to16 disjoint Sketch5 lanes of four logical CPUs (two physical cores),
selected from measured availability under the parent compute/source locks.
One math thread per process, no GPU,8GiB address space per child,128GiB aggregate
reservation and32GiB host reserve. Child watchdog450s, parent1800s. No changes to
other users' processes. Frozenv5 and all previous artifacts remain immutable.
