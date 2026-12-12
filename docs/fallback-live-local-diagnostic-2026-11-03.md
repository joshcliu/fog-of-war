# Normal-clock local fallback diagnostic

Four fresh Mac games are registered to test whether the two unchanged emergency
candidates remain correct when belief exhaustion occurs naturally against their
searching parent. The earlier wire tests covered only 12 plies, and the branching
tests explicitly injected depletion against a heuristic opponent. Neither checked
this longer interaction. This diagnostic does not replace or select a winner for
the registered Linux strength cohort.

Protocol: `benchmarks/plans/macos-misty-fallback-live-2026-11-03-v1.json`.
Runner: `benchmarks/misty_fallback_knowledge/live_diagnostic.py`.
Output: `results/macos-misty-fallback-live-2026-11-03-v1`.

| Order | Candidate | Color | Pair seed |
| --- | --- | --- | ---: |
| 1 | Private emergency + king shield | White | 1801001 |
| 2 | Same + one-turn hidden captor | Black | 1801101 |
| 3 | Private emergency + king shield | Black | 1801001 |
| 4 | Same + one-turn hidden captor | White | 1801101 |

The opponent is the unchanged idle-budget Misty parent. Candidate/parent flags,
native module and Stockfish are pinned to the existing Mac diagnostic manifest.
All games use 180+2 clocks and a 1,000-ply cap. There is no injected depletion,
memory extension, changed search policy or training. The same parent seed offset
is used in both colors of a pair. Outcomes are descriptive diagnostic results;
four games cannot establish playing strength.

Games run sequentially under the compute lock at nice 10 with a 6 GiB process-tree
RSS watchdog, a 3,000-second per-game bound and a 12,120-second total bound.
They stop for review at the first forfeit, clock, provenance or infrastructure
failure, preserving all played and unplayed entries. No replacement seeds,
extensions or tuning follow partial outcomes. Otherwise all four finish.

The postgame audit checks every accepted move's metrics, endpoint, private
observations, legality, both clocks, idle-budget behavior and exact emergency
selection. It reports natural emergencies and both guards' override counts,
including zero activation. The Mac launcher only replaces unavailable `/proc`
telemetry. Raw metrics are preserved; the copied Linux audit input waives its
virtual-address field. Actual memory enforcement comes from the outer watchdog.
This is explicitly not Linux memory validation.

At dispatch the local machine reported 12 logical CPUs and load1 2.32, with no
other local bot worker found. The first game was confirmed live through its exec
session and advancing decision telemetry. Use `progress.json` plus a live process
check for current state; this launch note is not a completion record.

Sketch5 remained above registered admission limits at the 23:07 UTC snapshot:
load1 269.46 and CPU pressure 20.06%, versus 192/10%. Its authenticated connection
worked and it had no live research job. The separate Linux preflight and 64-game
cohort remain unlaunched. Mac outcomes will never be pooled with those results.
Defaults, frozen artifacts, stopped cohorts and paused automations are unchanged.

## First completed game (partial snapshot)

Shield White, seed 1801001, won after 146 plies in 383.67 seconds. Both sides had
zero emergency decisions and no idle-budget recovery; neither additional guard
activated. The game's clock/protocol audit passed. This outcome therefore does
not establish that the emergency feature improved play.

The independent snapshot audit verified exact launch commands, all accepted
move/metric endpoints, frozen native/Stockfish/source hashes and replay/audit
digests. Evidence: `results/misty-fallback-live-review-2026-11-03/snapshot-1.json`.
One of four games is complete; captor Black was subsequently confirmed live.
Do not compare arms or tune from this partial result.

At 23:16 UTC Sketch5 CPU pressure had fallen to 9.58%, but load1 remained 264.47
against the 192 limit. No Linux preflight or match was dispatched.

## Second completed game (partial snapshot)

Captor Black, seed 1801101, drew by threefold repetition after 94 plies in 182.17
seconds. Both sides again had zero emergency decisions and zero guard activations.
The game's audit and an independent command/endpoint/both-clock/hash review passed.
Evidence: `results/misty-fallback-live-review-2026-11-03/snapshot-2.json`.
Two of four games are complete, and shield Black was confirmed live. Both paired
color evaluations remain incomplete; these outcomes do not compare arm strength.

A read-only placement review of the first game found that White's main set never
emptied and reported no truncation, peaking at 258,293 current worlds. Black's
set also stayed nonempty, then expanded rapidly late in the game and reported
truncation at 262,144 worlds at ply 145. Missing actual placements in small logged
root samples do not establish that the complete main set lost the position.
The losing side's late uncertainty is not proof that exhaustion caused the loss:
there were no emergency decisions, and it was already materially behind.
Evidence: `results/misty-fallback-live-review-2026-11-03/shield-white-placement-review.json`.

## Completed four-game diagnostic and loss reconstruction

All four games completed with clean clocks, commands, endpoints and provenance:
shield scored 1/2 (White win, Black loss); hidden-captor scored 0.5/2 (Black draw,
White loss). There were zero emergency decisions or guard activations on either
side in every game. The final independent audit covers 519 accepted decisions
across both players, source/native hashes and the pinned Stockfish identity.
Evidence: `results/misty-fallback-live-review-2026-11-03/completion.json`.
These descriptive scores do not establish emergency efficacy or select an arm.

Shield Black's final decision provides a useful separate diagnosis. At ply 95 its
22 logged roots were the full current retained set. Propagating each through its
own Kh8–h7 and the two delivered private observations produced exactly 781 unique
states at ply 97, including every logged final root. Every recorded per-action
king-exposure count matched the independent official-referee calculation. The
real state was present in both reconstructed endpoints. No referee truth entered
this reconstruction; it was opened only after the states and counts were saved.

Black chose g2–g1=Q. This exposed its king in 61/781 modeled states, versus 79/781
for g7–g6; promotion also had a higher recorded search value. In the actual board,
g7–g6 was the only move that avoided immediate capture by White's queen on e4.
This is an immediate escape, not evidence of a winning continuation. The observed
loss therefore was not caused by an empty main belief or a missing actual state
at this endpoint. It motivates investigating opponent-move likelihoods and threat
weighting, rather than assuming uniform retained-state counts are calibrated
probabilities. A generic no-worse-risk override would not change this decision.

Audit protocol/output: `benchmarks/plans/macos-misty-shield-loss-support-audit-2026-11-03-v3.json`
and `results/macos-misty-shield-loss-support-audit-2026-11-03-v3/gate.json`.
V1 failed before execution because the sandbox denied nice priority. V2 matched
all counts but failed two raw-FEN comparisons: native belief FENs use XFEN and
omit uncapturable en-passant targets. V3 corrects only the audit serialization to
the documented native XFEN rule; both earlier failures remain preserved. No bot,
move, data selection or gate criterion changed.

At 23:30 UTC Sketch5 had no live research jobs and its read-only capacity sample
was within limits (load1 150.15; CPU pressure 1.66%). The registered Linux preflight
still must pass its own three consecutive 20-second admission samples. The local
batch is terminal and its outputs are stable for transfer. No strength promotion.

## Bounded opponent-knowledge probe: negative development result

A separate diagnostic tested a conservative exact inference: when an enemy king
vanishes from a still-visible square and only one hidden adjacent destination is
compatible with two observations, remember that destination. Castling origins
are excluded. In 300 generated positions and all 15,118 pseudo-legal transitions,
the rule made 91 exact deductions and no incorrect deductions. This is sampled
regression evidence, not a proof covering all chess histories.

For each of the shield loss's 22 prior states, the probe constructed the
hypothetical opponent's two observations and legal moves. It used a fixed 50/50
mixture of uniform moves and possible attacks on an exactly inferred king square.
Unknown ray blockers remain uncertain. Move weights were normalized before
conditioning on our new observation, and probabilities of merged paths were
added. All states retained positive mass; no actual opponent action or referee
state was supplied to the model. The parent-state prior remained uniform.

Only one prior state yielded this narrow hidden-king deduction. The model did
not reverse the risk ordering: promotion had 7.87% modeled exposure versus 9.23%
for g7–g6. Uniform trajectory probabilities gave 7.03% versus 9.12%; flat current
states gave 7.81% versus 10.12%. These are conditional toy-model masses, not
calibrated loss probabilities. This known loss is development data, and no new
bot decision, held-out test or strength game was produced. No coefficient tuning
or policy integration follows the negative result.

Evidence: `results/macos-misty-opponent-knowledge-probe-2026-11-03-v1/gate.json`.
Protocol: `benchmarks/plans/macos-misty-opponent-knowledge-probe-2026-11-03-v1.json`.
This probe does not replace the current solver's Resolve weights. The paper's
[Appendix C.3](https://arxiv.org/html/2506.01242v2) already mixes uniform
root-infoset mass with blueprint reach; our probe instead examines a restricted
history-based behavioral model. It is not a faithful implementation or a novel
claim about that published method.

The registered Linux preflight was launched as
`sketch5-misty-fallback-knowledge-preflight-v1` (PID 845528) after a stable source
transfer verified 6,528 files. Its own host-admission checks initially held
execution, then admitted the first tests. No separate games job has launched;
all ten checks and an independent terminal audit must pass before the registered
16 safety and 48 screen games can start. Local source changes since this transfer
are analysis-only and have not been uploaded during the remote source lock.

## Linux preflight completed; registered cohort dispatched

The original Linux preflight completed at23:47:25 UTC with all10 processes
passing. Default-off and healthy-search fingerprints matched the frozen parent;
both injected deadline paths retained completed policies. Every attempt had its
registered CPU affinity, memory budget and three consecutive admission samples.
Total admission waiting was760.10seconds. No test was rerun after SSH expired.
Independent audit: `results/misty-fallback-linux-review-2026-11-03/preflight-completion-v2.json`.
The first audit incorrectly required an empty error field even for the deliberate
whole-turn deadline injection. Its report and source are preserved; the corrected
audit permits only that exact injection label and verifies checkpoint retention.
No policy or preflight criterion was changed.

The separately registered cohort was dispatched once as
`sketch5-misty-fallback-knowledge-screens-v2`, PID1250087. Its unchanged protocol
is `benchmarks/plans/sketch5-misty-fallback-knowledge-screens-2026-11-03-v2.json`.
It runs16 safety games, then24 normal180+2 games per arm against the frozen
idle-budget parent, sequentially on2 physical cores plus their SMT siblings and
no GPU. Selection waits for both complete eligible screens; there is no automatic
promotion, resume of the original100, or pooling with Mac results.

The24 previous Linux parent-match games averaged284.59seconds each. Combined with
the mandatory60seconds of admission samples per game and the safety stages, that
suggests roughly5hours if host pressure stays acceptable; additional admission
waiting can extend it. This is an estimate, not a completion guarantee.

## First Linux safety failure and scheduling repair

The Linux cohort is terminal, with one attempted safety game, zero clean safety
games and zero strength games. Shield Black at seed 1771101 drew at the 80-ply
cap in 26.61 seconds. There were no forfeits or clock anomalies. The required
independent king-risk audit failed at ply 53: a 0.3025-second turn published a
searched move after the 1,000-world risk scan reported `scan deadline`. Its scan
started late and ran for only 7.68 ms. The belief still held 17,713 current worlds.
This is a scheduling failure, not evidence that belief exhaustion caused that
move. At ply 55 a separate Stockfish deadline produced an emergency with 1,360
current worlds; no completed search policy was available there.

Preserve `results/sketch5-misty-fallback-knowledge-screens-2026-11-03-v2` and job
`sketch5-misty-fallback-knowledge-screens-v2`; do not restart or reuse its seeds.
The mandatory scan gate remains unchanged. No point score is strength evidence.

The isolated `benchmarks/misty_early_guard/` repair computes the same bounded
independent risk table before search, validates its exact snapshot on reuse, and
attaches search values only after search completes. It consumes the original
absolute deadline. Placeholder values cannot authorize a move override. It is
disabled by default and does not include shield/captor changes.

A new local mechanism diagnostic is registered at
`benchmarks/plans/macos-misty-early-guard-2026-11-03-v1.json`. Its eight processes
check native counts, default-off/fixed-work parity, both interruption paths,
cache identity, hook cleanup and two fresh 20+0.2, 80-ply direct-controller
simulations. Existing mandatory audits apply to both players. Mac diagnostic
results do not substitute for Linux preflight or strength evidence.

The local early-scan diagnostic passed all eight processes. Parent, disabled and
enabled fixed-work fingerprints matched exactly, including moves, roots, values,
policies, engine RNG and risk counts. Both search and commit interruptions retained
a complete scan. Both 80-ply private simulations passed: 80 candidate searched
decisions total, zero emergencies on either side, and all 80 candidate tables
complete. Mean candidate decision time was 0.282/0.289 seconds by color; maxima
were 0.335/0.336 seconds. These are 20+0.2 diagnostics, not 180+2 strength results.
The independent read-only audit verified all 113 source/evidence pins and eight
exit-zero processes; see `results/misty-early-guard-review-2026-11-03/local-completion.json`.

Linux replication launched as `sketch5-misty-early-guard-preflight-v1`, PID 1393015,
and was verified live with its compute lock acquired. Protocol:
`benchmarks/plans/sketch5-misty-early-guard-preflight-2026-11-03-v1.json`. It checks
nine subprocesses, including actual 80-ply wire games in both colors, with the
original frozen parent, pinned CPUs and unchanged audit gates. It cannot launch
strength games automatically. No runtime defaults or frozen artifacts changed.

## Linux result and controlled follow-up

The early-scan Linux preflight completed all nine processes and passed independent
command, source/hash, admission, memory, clock, startup and raw-move auditing.
Admission consumed 540.07 seconds. The white wire game ended after 56 plies;
the black wire game after 60. All 41 candidate searched decisions had complete
early risk tables. The candidate nevertheless made 17 emergencies in the black
game: every one was unfinished-empty belief, not a failed risk scan. The parent
made 23 unfinished-empty emergencies across the two short-clock games. This
confirms the scheduling repair addresses the scan defect, not belief exhaustion.
The games are engineering checks, not strength evidence.

Both fallback compositions then passed 15 local checks: exact family-parent/off/on
healthy fingerprints, both deadline interruptions, default-off adapter delegation,
and identical private emergency continuations after injected depletion. These
known fixtures validate composition only; they are not new recovery efficacy data.

The fresh registered successor is
`benchmarks/plans/sketch5-misty-early-guard-screens-2026-11-03-v1.json`. It compares
three arms against frozen idle-budget Misty: early scan alone, early scan plus
shield fallback, and early scan plus hidden-captor fallback. First it repeats
15 composition checks on Linux, then completes 24 safety games (8 per arm), then
72 normal-clock screen games (24 per arm). All timed games remain sequential,
180+2 for strength, with the existing source/compute locks and resource limits.
All eligible screens must finish before selection. Advancement is at least
15/24 with zero forfeits and clean audits; at most one arm may advance. The
separate 18/24 goal and checks against Adaptive, auxiliary and earlier Misty
remain unfulfilled. There is no automatic confirmation or default promotion.
The schedule/audit harness passed all 96 scheduled-game checks and rejected
incomplete/duplicate/failing results and corrupted risk-table provenance.

The successor dispatched once as `sketch5-misty-early-guard-screens-v1`, PID
1500034, at 00:34:42 UTC on November 4 (November 3 local). It was verified live
and holding the compute lock, with host admission active before the composition
checks. No games had started at that status check. Its historical runtime estimate
is about 7–8 hours plus extra host waits. Do not upload changed source while this
worker holds its source lock. Keep both automations and the old root128/100-game
confirmations paused/stopped as previously instructed.

At 00:36:21 UTC the worker was still live and had passed all 15 Linux composition
checks. It entered admission for the first planned short-clock safety game,
early-only Black at 1851101. Completed safety/strength counts were both zero.
This is a verified transition past the mechanism gate, not a strength result.
