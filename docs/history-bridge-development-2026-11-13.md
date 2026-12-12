# Using later private observations to preserve plausible histories

Registered November 13, 22:43 UTC; closed and independently reviewed at 22:53 UTC.
**Development gate failed.** Experimental inference component; no training,
playing bot integration, games, release change or strength claim.

## Why this follows the failed qualification

The previous history-guidance qualification closed with zero of40late queries
completed by any arm in3seconds. With a longer work allowance, modeled priors
completed8/10of40;32/30still exhausted. Both cost and discarded support matter.
The twenty families used there are now consumed development data, not a new
holdout. See [the failed qualification](history-guidance-qualification-2026-11-13.md).

There is a distinction between an opponent's action policy at a historical turn
and our inference about that action after receiving more observations. The
opponent policy can use only their hypothetical private past. A reconstruction
proposal can also use our later observations, provided they all precede our
current real decision. It cannot use the actual hidden trajectory.

The SIXO paper explains that improving proposals alone can fail: filtering
resampling can remove trajectories that the proposal correctly guided toward
later evidence. Its approach changes intermediate targets using positive
lookahead potentials, with an unchanged final target. This is a relevant
mechanism, not proof that it caused our failure. [Lawson et al., NeurIPS2022](https://proceedings.neurips.cc/paper_files/paper/2022/file/fddc79681b2df2734c01444f9bc2a17e-Paper-Conference.pdf).

Twisted SMC also has applications to constrained sequence generation, where
partial sequences are prioritized by estimates of how well they can satisfy
the final constraint. A hidden chess move sequence is another constrained
sequence, but its exact legality, private observations and captures require
our own transition model and validation. [Zhao et al., ICML2024](https://proceedings.mlr.press/v235/zhao24c.html).

## The bounded implementation

`research/history_bridge.py` is separate from all frozen samplers and defaults.
It uses the qualified native rules backend. No model is trained or selected.

At a hypothetical prefix h_t, compute L_t: the probability of matching the
next hidden move and adjacent recorded own actions, under a uniform legal
opponent action. The window has at most one unknown action and two known own
actions. Enumerate this short window exactly, including fog visibility,
castling, en passant, terminal states and repetition counts.

The positive potential is psi_t=0.01+0.99L_t. At the current transcript endpoint,
psi_T=1 exactly. The floor preserves positive support. A cache includes FEN,
repetition counts and transcript depth, and is private to a frozen query;
distinct histories and both players' private memories remain separate.

Among immediately compatible children, propose with q proportional to the
child potential. The proposed action still undergoes exact private-history
validation. Two experimental arms isolate the resampling mechanism:

- **Proposal only:** ordinary weight multiplier p/q.
- **Twisted:** multiplier (p/q)(psi_child/psi_parent).

The potential ratios telescope to a path-independent constant at the endpoint,
so the final target remains the uniform-legal-action history model conditioned
on our transcript. This is neither a calibrated real-opponent posterior nor
uniform weighting over distinct boards. It is not a drop-in claim of Obscuro
parity. Approximate finite-particle inference can still lose support.

Potential work advances one bounded task per call and preserves progress across
deadlines. A potential requires at most two native batches. Partial endpoints
are never published. Potential cache initialization and query costs are inside
the inference budget; independent audits run afterward.

This adapts the twisting principle using an exact short-window potential. It
does not reproduce SIXO's learned density-ratio model or provide a learned
full-transcript inference network.

## Registered comparison

Protocol: `benchmarks/plans/sketch5-history-bridge-2026-11-13-v1.json`.
Runner: `benchmarks/history_particles/bridge_study.py`.
Job/output: `sketch5-history-bridge-2026-11-13-v1`.

Use32pinned CPU lanes32–63,64GiB aggregate RSS watchdog, source and compute locks.
No GPU benefits this exact-rules workload. Contract seed2111146101; query
seeds2111146201–6320. All120consumed queries, both colors at16/32/48plies, are
included. Every arm has64particles, a3second primary budget and a12second
extended diagnostic budget,50ms slices and cold per-query caches. Arm order
cycles by query and reverses between budgets. Record wall time, native work,
completed depth, exhaustion, diversity, hidden-square error and later
observation support. No equal-work or new-holdout claim.

Exact synthetic posterior enumeration, independent Python potential evaluation,
path p/q and generation-weight checks, disabled intermediate parity and exact
resumption precede the comparisons. Any integrity, provenance, infrastructure
or elapsed violation stops the study for review. No rerolls.

Twisted is the sole prespecified primary arm. Advancement to **fresh component
qualification only** needs six more complete3second queries than control, at
least one complete48ply query, at least5%lower hidden-square Brier and no worse
occupied/empty errors. Proposal-only is diagnostic. Missing outputs receive
the pre-existing uniform-seven-category audit score, not a playing fallback.

A passing development result would still require untouched grouped validation,
then a separate opt-in bot integration and actual safety/strength games. A
failure should identify whether guidance, resampling or computation remains the
limiting factor; it must not trigger an unchanged rerun or floor sweep.

## Results and reporting repair

Supervisor2837789 ran for292.6 seconds on32CPU lanes, with14.64GiB peak aggregate
RSS. It closed at22:48:46UTC and was verified absent at22:49:57UTC. All120queries,
720arm/budget executions and their independent original-runtime audits finished.
The largest sampling slice was120.2ms, within the declared550ms limit.

The parent runner nevertheless exited with an infrastructure error: it used the
immutable `save()` helper to update `progress.json`, which raised FileExistsError
on its second write. The process-pool context allowed already-dispatched workers
to close. Preserve the original failed status, log and output. No inference was
rerun, no seed changed, and no result was dropped.

A separately registered closed-output review reconstructed the final tables from
all120sealed summaries. It checked1,136hashes, replayed16,640published path
records and checked502,604generation-weight ledger entries. It independently
recomputed private endpoint metrics and gate arithmetic. All checks passed;
the original Linux auditor had also recomputed proposal probabilities using
independent Python rules. Source/input hashes match the pre-execution manifest.

Reconstructed results are under
`results/local-history-bridge-closed-review-2026-11-13-v1`, with protocol
`benchmarks/plans/local-history-bridge-closed-review-2026-11-13-v1.json`.
Do not interpret the recovered tables as an originally successful supervisor.
The repair is reporting-only, and does not authorize new strength games.

| Budget / arm | Complete | Exhausted | Deadline-incomplete | Hidden Brier | Complete at48plies |
|---|---:|---:|---:|---:|---:|
| 3s uniform | 60 | 45 | 15 | 0.6678 | 0/40 |
| 3s proposal only | 17 | 6 | 97 | 0.7791 | 0/40 |
| 3s twisted | 16 | 3 | 101 | 0.7820 | 0/40 |
| 12s uniform | 62 | 58 | 0 | 0.6626 | 2/40 |
| 12s proposal only | 50 | 46 | 24 | 0.6790 | 1/40 |
| 12s twisted | 55 | 34 | 31 | 0.6637 | 1/40 |

Lower error is better; absent outputs receive the preregistered uniform-category
score. Every primary gate failed. Lower exhaustion alone is misleading because
many more guided queries failed to reach the endpoint before their deadline.
At the48ply targets,3second mean completed depth fell from28.5 to12.2.

The extra resampling guidance completed five more queries than proposal-only at
12seconds, but remained below uniform control. On the47queries both uniform
and twisted completed at12seconds, Brier was0.4436 versus0.4393: a small
descriptive difference on a selected subset, not a qualification or strength
result. This run does not establish that learning a twist would help.

## Concrete private-history example

The first lexicographic case where twisted completed and both controls exhausted
was `0qmw2ug6-black-ply32` (Team319 versus Crimson Fog). Atply31, Black's private
view changed from its pawn on e4 to a white pawn there; f3 became hidden. The
recorded own reply was Nf6xe4. Uniform and proposal-only lost all paths at31.
Twisted retained one compatible lineage and reached32in9.606seconds, versus
2.363seconds for the uniform control to exhaust. Its hidden Brier was0.48,
but the actual full board was absent.

After resampling that single survivor, the population had64particles and
nominal ESS64, while containing only **one distinct history**. Before the capture
the weight ESS was also high. This demonstrates why particle count or current
weight ESS alone is an inadequate diversity/coverage diagnostic. The inferred
earlier white moves differed from the true path, while matching all received
observations. Referee truth was used only after sealing.

At the same game's16ply query, uniform completed in1.167seconds. Twisted needed
3.884seconds and4,304native batches versus1,024for control. It produced61rather
than46distinct histories and slightly lower Brier, but missed the3second limit.
The component pays heavily for repeatedly enumerating short future windows.

## What this changes

Keep the frozen submission unchanged. Its rechecked SHA256 is
`55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d`.

The next architectural question is **amortized transcript inference**: encode
all already-received private observations once, then cheaply score hypothetical
prefixes against that evidence. A learned backward encoder/potential is a
research candidate, not an admitted model. Preserve the positive floor,
endpoint correction, exact path legality, own-action interventions and both
hypothetical private memories. Separate targets/proposals explicitly.

Before training, register grouped data splits and one bounded hypothesis. Use
replay-valid prefixes and private transcripts, with labels obtained only in
offline teacher generation. A cheap surrogate for the exact short-window
potential can isolate computational cost, but would not establish that a
longer-history model solves support loss. Distinguish these experiments rather
than silently changing both horizon and inference target. New validation must
exclude these20consumed families and all their grouped relatives.

No successor is registered or launched. Full-game safety, balanced strength
screens, independent confirmation and population checks still follow any
successful fresh component qualification. This result provides a failed
baseline and a concrete bottleneck, not a new playing checkpoint.
