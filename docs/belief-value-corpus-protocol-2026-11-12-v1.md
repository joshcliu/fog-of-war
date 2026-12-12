# Fresh private-belief corpus, version 1

Registered before execution. This is a data/instrumentation study, not a new
playing candidate or a strength screen. It follows the failed archival history
models: a last-seen board alone did not improve prediction over search-score
calibration. The new architectural hypothesis is that an evaluator conditioned
on joint compatible worlds and private history may guide imperfect-information
search better than a perfect-information leaf score. This collection only
establishes data availability and integrity; it cannot establish that hypothesis.

## Frozen behavior and inputs

Use the complete frozen Linux Fogitos v5 payload and two frozen C++ opponents:
Linux Adaptive and auxiliary recovery (historical 58/100). No bot source, default,
search hyperparameter, guard, or belief cap changes. Run the actual v5 launch
chain. A wrapper records the post-search raw policy/value, searched root FENs,
the current private observation, legal moves, selected move, and a separate
uniform sample of up to 256 compatible endpoint boards. The sample describes
the retained enumeration, not a calibrated posterior or guaranteed truth.

The logging RNG is separate, keyed by seed, side and private ledger digest.
Capture compares search RNG, belief stats, scheduling stats, snapshot, digest,
event count and committed own move before/after. Absent or incomplete search
values are explicitly unavailable; never reuse a stale value on an emergency.
Logging runs after the frozen decision and its serialization/write time remains
on the referee clock. Require <=50ms per logged turn; record the actual overhead.
The actor receives no referee board, replay path, opponent action, outcome,
opponent identity or split. True boards may be inspected only in passive audits.

## Qualification and stopping

Eight existing development private histories (both colors of the first four
discovery-v5 pairs, at plies24/25), fresh seeds90100001–90100008. Compare the
previously qualified unchanged JSON actor with the logging wrapper at16fixed
search iterations. Require identical raw policy/value/iterations, searched
worlds and belief identity. No search errors/interruption; normal timed guard
incompleteness is retained and reported. Legal selected actions and normal turn
budget+.3s required. Validate every sampled board against that private view and
legal actions. Six independent telemetry corruptions must be rejected per case.

If all eight pass, run six32ply smoke games: one game in each color against each
opponent, fresh90110001–90110006 seeds. Require no forfeits, private-protocol and
clock integrity, nonmutating telemetry, <=50ms logging, process-group turn
isolation and <6GiB sampled RSS per bot. Natural early terminals are accepted;
the32ply cap is explicitly censored. These smoke games never enter model fits.

Only then collect384parent games:64balanced-color pairs against each of the three
opponents. Seeds90200001–90200064(v5),90201001–90201064(Adaptive), and
90202001–90202064(auxiliary), with opposing actor seed+1,000,000. Seeds select
engine randomness, not a different initial chess position. All use180+2 clocks,
the unchanged frozen turn budget, and a256ply collection cap. Cap outcomes are
censored, never labeled draws for learning. Require <=5%censoring overall;
preserve failures and all attempted games. Any integrity, crash, timeout or
provenance error stops new admissions; already active games finish and are
preserved. No rerolls or replacement seeds. No automatic model fitting, branch
rollouts, strength games, confirmation, arena upload or default promotion.

## Groups and future use

All sides, turns and later descendants of a parent color-pair share one family.
Before outcomes, allocate40/12/12families per opponent to train/validation/test
using shuffle seed90300001. This gives120/36/36nominal families. Matching24ply
physical move prefixes or duplicate completed trajectories will be unioned
before any fit; a cross-split union moves the entire group to training and is
reported, never counted as independent held-out data. Require at least80/24/24
remaining independent groups before a subsequent predictive study. Any further
collection requires its own fresh protocol. Reserve validation/test labels from
model selection until the model/fit protocol is fixed; integrity audits are
allowed. Do not use short qualification/smoke games or old failed-model holdouts
as fresh test data.

The parent outcomes are values under the recorded policies and actual hidden
worlds. They are not minimax values, counterfactual leaf targets, or labels for
each sampled board. Search integration will require a separate held-out gate
and tests of the training-to-search distribution change. A later branching study
must preregister action selection, continuation policies and seeds; the C++ bots
have no qualified cold private-history restoration interface, so do not claim
their parent identity establishes their use as continuation opponents.

## Resources and evidence

One parent source/compute lock; up to32parallel lanes, each two physical cores
and four sibling logical CPUs on one NUMA node. Select lanes by a short activity
sample and memory availability, with12GiB admitted per game and32GiB reserve.
Each process inherits6GiB address-space limit. Two concurrent startup slots
apply before the normal15s initialization timer; playing games stay parallel.
No GPU is useful for this frozen-engine collection. Record load, affinity,
memory, process IDs, internal and charged time, all protocol streams, raw engine
logs, failures, source/binary hashes before/after and sampled-truth audit counts.
Qualification watchdog900s; game watchdog2400s. Independent fetched verification
must precede using the corpus or claiming that the collection passed.
