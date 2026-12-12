# Submission composition, November 13

**Final handoff, 20:21 UTC.** Both selected and original archives match the
validated release SHA-256. The root-weighting qualification and both subsequent
direct marginal-model development fits have now completed and failed their
prediction gates; neither supplies a qualified addition. Streaming recovery
also failed its 100-game confirmation (48.5 points). The selected combination
therefore remains unchanged. No additional games were run for this identity
check; the complete Linux runtime, 78-game population/safety review and archive
audit below remain the validation evidence. The latest receipt is linked from
`submission/selected/selection.json`. This is a submission-ready checkpoint,
not evidence that it beats every historical bot or reaches the top five.

**Latest selection review: 17:30 UTC.** The user renewed the request to compose
the submission from all experiments. Reconciliation of the completed studies
still supports the package below. Both selected and original ZIP hashes match
the independently validated artifact; no new binary was needed. The newer
learned root-weighting result improves archived prediction scores but has not
changed a move or won a game. Portable raw-model parity has passed. The six-model
ordered-development study subsequently completed and failed its two-seed gate;
its independent audit passed at 19:17 UTC. The separately registered raw-root
weighting qualification subsequently completed and failed its two-model gate;
its closed archive and error analysis passed. None is part of this release.
The identity receipt is
`results/submission-composition-2026-11-13/composition-review-20261113T173012.json`.
The existing full runtime and 78-game audits were reused, not rerun or counted
as additional evidence. No new arena upload occurred.

The selected checkpoint is the **existing combined Misty release**, with a new
auditable handoff and fresh population validation. It is **not a newly improved
policy**. Its local archive name was Fogitos v5; the arena assigned that exact
archive version 4. Reuploading identical bytes would not improve its play.

The user requested assembling a submission from the accumulated experiments.
We reviewed the historical strength results, later architecture/model studies,
correctness fixes, and exact release lineage before selecting the package.
The evidence supports retaining the strongest demonstrated combination rather
than combining individually unsuccessful features. No model is included in this
package and no new feature is selected from this validation's outcomes. Separate
model research has since resumed; its current status is recorded below.

## Included combination

| Component | Why it belongs |
| --- | --- |
| Bounded Misty native search and Stockfish leaves | Stable tested foundation; private observations only |
| Resolving throughout the game | Historical 18.5/24 vs Linux Adaptive and user-shortened 16/20 follow-up |
| Idle Budget | 19/24 vs Adaptive and 15/24 vs all-game Resolve; uses spare turn allowance to finish belief work |
| Seed-once, counterfactual reach, private castling fixes | Regression-tested solver/rule corrections already in this release; their standalone evidence does not establish a general strength improvement |
| Fog en-passant serialization repair | Fixes the deployed rule mismatch/crash; raw v3 is not a safe release base |
| Catastrophe short-circuit | 16.5/24 vs its repaired parent; subsequent five-opponent results below |
| Bounded work and completed-policy retention | Preserve completed decisions across deadlines and bound evaluator lifecycle |
| Private diagnostic logging | Bounded stderr records of beliefs, policy, guards, timings and errors; no extra searches |

The selected policy keeps the tested 262,144-world belief cap, 32 search roots,
8,192-node tree and clock-dependent allowance capped at five seconds. A large
belief and the small set of search roots serve different purposes. This package
does not claim that either exhaustively covers the real hidden position.

## What the experiments do not justify adding

Scores below are from different parents, clocks/platforms and protocols; they
are **not a shared Elo ranking**. Archived reports remain authoritative.

| Direction | Relevant evidence | Release decision |
| --- | --- | --- |
| Native C++ auxiliary recovery | 58/100 vs Adaptive, paired interval 49–67% | Retain as opponent/checkpoint, not transplant into Misty |
| Broader roots / adaptive timing | 4,096 family 7.5/24; anytime 13/24; adaptive time 12/24; Misty timing variants 9.5,13.5,13/24 | Keep tested search/timing settings |
| Growth / tactical refresh / combination | 9/24,10/24,10/24 | Exclude |
| Continued search tree | 13.5/24 vs cold including a crash; 5.5/24 vs release | Exclude |
| Directed world discovery | 10.5/24 vs random additions and 10.5/24 vs release | Exclude |
| Learned public move prior | 11.5/24 vs uniform control; 13.5/24 vs release | Exclude |
| Monotonic material guard | Corrects a real same-sample inconsistency; 12.5/24 vs release, no forfeits | Keep opt-in checkpoint; no established strength gain |
| RL/self-play policy | Improved against its warm start; 0/24 vs historical Misty on Mac | Exclude |
| Learned action/continuation values | Offline gates failed; predicted overrides did not improve paired continuation points | Exclude |
| Joint neural belief sampler | Likelihood gain below gate; constrained decoder fixes inventory violations but worsens predictive Brier | Exclude |
| Observation ordering / solver workspace / repetition work | Some engineering checks passed; no established Linux full-game improvement | Keep separate research artifacts |

The monotonic-guard diagnostic and the empty-belief emergency examples are real
remaining weaknesses. Keeping them out of this evidence-selected policy is not
a claim that those bugs are harmless or that the release has no known flaws.
They remain candidates for a separately justified repair release.

## Previous population results and present limits

The selected catastrophe-shortcut checkpoint's completed previous cohort scored
16/24 vs Adaptive, 14.5/24 vs auxiliary recovery, 13.5/24 vs opening-only Misty,
12/24 vs all-game Resolve and 14.5/24 vs Idle Budget. There were no forfeits.
These results support a viable checkpoint, not universal superiority, a passed
100-game confirmation, or a top-five leaderboard claim.

The completed fresh validation was registered in
`benchmarks/plans/sketch5-submission-composition-2026-11-13-v1.json`:

- Six 30+0.5 safety games, both colors against each of three strong opponents.
- Then 24 fresh 180+2 games each against auxiliary recovery, Resolve and Idle
  Budget: 72 population games, with unchanged package and opponent identities.
- Up to 24 disjoint four-logical-CPU lanes, two concurrent initializations,
  per-worker 8 GiB and aggregate 64 GiB RSS watchdogs. No GPUs are useful here.
- Source and compute ownership, full replay/private-input/clock audits, opponent
  pause/resume, diagnostic-log decoding, and before/after artifact hashes.
- No retries or tuning on results. Failures preserve outcomes and stop new
  admissions. At least 15/24 against every opponent is a favorable population
  screen only; it does not promote a default or prove a new improvement.

## Submission handoff

`dist/fogitos-selected-2026-11-13.zip` is byte-identical to `dist/fogitos-v5.zip`:
SHA-256 `55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d`.
It has 1,097 entries, 94,433,125 compressed bytes and 174,870,812 expanded bytes.
Every manifest entry, archive CRC and path was rechecked. Source, licenses,
frozen Linux native library, evaluator, runtime dependencies, launcher and
bounded logs are included. Access configuration and credentials are excluded.

The official starter README was fetched anew and saved under
`results/submission-composition-2026-11-13/official-starter-README.md`.
The package is within its 128 MiB compressed / 512 MiB expanded / 10,000-entry
limits. Its Linux CPython 3.14 ABI matches the documented interpreter family;
Sketch5 validation is not a new arena sandbox test. The same archive previously
passed arena validation. No new upload or activation has occurred.

At the initial release review, the newest data collector had failed on a metadata
timeout with zero replay downloads. Its partial cache and failure are preserved.
Later collection and model studies are recorded below; they do not change the
selected release.

## Completed validation and recommendation

The Sketch5 job finished November 13 at 09:42:55 UTC, in 1,157 seconds. All six
safety games and 72 normal-clock games completed, with no forfeits, source
changes or protocol/clock audit failures. The supervisor was verified absent.
The independent local reviewer then reconstructed every legal move, both
players' observations and terminal outcomes, and reproduced all scores.

| Opponent | Points | W / D / L | Descriptive paired 95% interval |
| --- | --- | --- | --- |
| Auxiliary recovery | 11/24 | 8 / 6 / 10 | 31.3–60.4% |
| All-game Resolve | 14/24 | 12 / 4 / 8 | 41.7–75.0% |
| Idle Budget | 11/24 | 9 / 4 / 11 | 25.0–66.7% |

No matchup reached 15/24. All intervals include 50%. These are fresh parallel
validation results, kept separate from the earlier serial cohort. They do not
identify a universally strongest bot or support a new stronger submission.
**Keep this verified checkpoint; do not relabel it as a new improved version or
reupload identical bytes expecting different strength.** No automatic
confirmation, default promotion, arena upload or activation follows.

The audit verified 1,478 source pins and 2,803 total input/runtime pins. Maximum
sampled bot-process-tree RSS was 616,136,704 bytes; the job's aggregate RSS peak
was 20,663,554,048 bytes. The longest logged decision was 4.981 seconds and the
largest measured logging overhead 3.061 ms. These measurements do not prove
equivalence to arena hardware or a new arena sandbox test.

There were 43 empty-belief/emergency decisions among 3,267 population decisions.
Five of the 29 losses had any such decision; 24 losses had none. Optional material
guards were interrupted on 409 decisions and retained their input move, as
required. No logged records were dropped. Therefore operational stability does
not imply sound decisions, and exhaustion alone does not explain most losses.

Post-decision replay examples, using only saved actor information for what the
bot knew and referee truth afterward for the audit:

- `population-misty-resolve-101220101-black`, ply 29: `Ne7-d5` left the king
  capturable by the hidden rook on e1. The bot retained eight partial-coverage
  worlds and searched all eight; none represented this immediate king capture
  or matched the actual piece placement. Its completed independent king check
  also examined those eight worlds. Prior dropped continuations were logged.
  This is a concrete nonempty-but-inadequate belief example, not a fallback.
- `population-misty-idle-101220202-white`, ply 110: `Kh2-h3` lost to a hidden
  rook on d3. One of 32 saved roots represented immediate king loss; the full
  current set had 262,144 worlds and partial coverage. An optional material
  guard was interrupted, while the independent king check completed and kept
  the move. This cannot be classified simply as absence of danger from search.
- `population-misty-idle-101220206-black`, ply 61: an empty belief led to
  emergency `f6-f5`, leaving a hidden rook capture of the king. This game did
  suffer actual exhaustion, alongside a substantial material deficit.
- `population-misty-idle-101220201-white` is a representative win: no empty
  belief, three final search roots including the true placement, and no
  immediate king-loss reply to the final own move.

These cases explain why neither an untested ensemble nor the failed neural
proposal should be silently added to the release. A future improvement needs
evidence for better supported hidden states and move evaluation across the
population, in addition to legal, timely execution.

Evidence: `results/submission-composition-2026-11-13/independent-review.json`,
`private-gameplay-examples.json`, `archive-audit.json`, and the complete study
under `results/sketch5-submission-composition-2026-11-13-v1`.

## Final handoff recheck

The final archive check at 12:01 UTC verified all 1,096 manifest file hashes,
ZIP CRC, safe paths, executable launcher, size limits and exact identity with
the previously validated release. The receipt is
`results/submission-composition-2026-11-13/final-handoff-integrity.json`.
No binary, policy or archive byte changed. The embedded package manifest is a
build-time record; subsequent validation is recorded in the external reviews.

The later streaming-recovery confirmation finished at 48.5/100 points
(38W/21D/41L), zero forfeits, paired 95% interval 39–57.5%. It failed its
strength gate and remains excluded. Its selected 15.5/24 screen is not pooled
with confirmation. See `recovery-confirmation-results-2026-11-13.md`.

The independent inventory-conditioned learning pipeline has passed engineering
checks on already-used training fixtures. That is not a qualified prediction
model or a playing-strength result, so it is also excluded. The separate V3
public collector completed 3,614 replays at 12:00 UTC (1,412 downloaded and
2,202 reused); these data still need collection audit and fresh-family freezing
before any real learning study. This completion supersedes the earlier
collector status above and does not change the release selection.

## Later model evidence reviewed for this handoff

The subsequent inventory-conditioned learning study completed with clean
independent audits. Both seeds failed its prediction gate: log-loss gains were
4.28% and 3.94%, and sampled piece-location Brier scores remained worse than
the raw controls. See `inventory-conditioned-learning-results-2026-11-13.md`.

Explicit remaining-inventory inputs then improved development log loss by
3.69% and 4.39% over inventory masking alone, but again missed the 5% gate and
remained worse than the raw controls on sampled piece-location Brier scores.
This comparison used a grouped split of the original training pool, not fresh
held-out generalization evidence. All six fits and evaluations completed and
passed independent integrity review. See `budget-development-results-2026-11-13.md`.

The spatial-attention comparison subsequently completed all six fixed fits,
evaluations, and independent reviews. Both seeds failed: post-opening NLL was
0.32% and 1.18% worse than the paired budget-only controls, and the required
piece-location Brier comparisons failed. CPU latency and inventory validity
passed. See `spatial-belief-development-results-2026-11-13.md`; this is
development-only evidence, not a playing test. Its earlier engineering
qualification erratum remains preserved.
None of these models is included in the selected submission. These later
results leave the selected ZIP, policy, defaults and release recommendation
unchanged; assembling the submission does not establish that it is stronger
than every historical checkpoint.

The subsequent fixed8/24epoch comparison improved development log loss by
10.26%/11.14%, but only one of the two seeds passed every prediction check.
The cohort failed because the other seed still worsened all-hidden-square
Brier against its equally long-trained control. It is also excluded; see
`optimization-budget-development-results-2026-11-13.md`. No selection of the
passing seed, integration, new game or ZIP change follows from that result.

The separately qualified two-order decoder completed its six-fit development
study and failed the two-seed gate. It is excluded; see
`ordered-belief-development-results-2026-11-13.md`. The subsequent fresh root
weighting qualification also failed, as documented in
`root-weighting-results-2026-11-13.md`. No learned prior was integrated.
The selected ZIP remains the same previously audited local v5 / arena v4 bytes.
