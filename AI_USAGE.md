# AI assistance log

## October 19, 2026 — project setup

Tool: OpenAI Codex.

Assistance: inspected arena replays and course starter documentation; helped
organize the Obscuro-inspired research direction; created the repository layout,
agent launcher, local evaluation and packaging scripts, CI configuration and
documentation; installed pinned dependencies and ran checks.

The MIT starter and tests are attributed upstream work, not original agent code.
The initial policy delegates to the starter's random policy. No Obscuro algorithm
or learned model is implemented in this setup. This log records this phase only;
add earlier brainstorming and later implementation assistance as appropriate for
the final course disclosure. Team members should review and understand the code.

## October 20, 2026 — first belief-based agent and local study

Tool: OpenAI Codex.

Assistance: checked the arena's team-level rating policy; implemented a bounded
particle belief tracker, observation filtering, common-action heuristic scoring,
king-risk and last-seen-threat features, protocol wrapper, an in-process simulator,
synthetic hidden-attacker scenarios, component comparisons and regression tests;
ran pilot and held-out evaluations and documented limitations.

This code is AI-assisted. It is not an implementation of Obscuro, CFR, learned
opponent modeling or neural self-play. The original MIT referee, legal-move
reconstruction and baseline code remain unchanged and attributed. Team members
should inspect the implementation and reproduce the experiments before using
the results in a course submission. No new candidate has been activated.

## October 20, 2026 — paper reference reconstruction

Tool: OpenAI Codex.

Assistance: read Obscuro v2 and the prior ZS21 evaluator specification; audited
public third-party implementations; wrote a separate Python reconstruction of
position enumeration, perfect-recall tree search, PCFR+, subgame gadgets,
order-two carryover, expansion and purification; built official Stockfish 14;
added analytical games, integration tests, a paired subprocess benchmark and
an explicit fidelity audit. The authors' implementation was not obtained.

This is AI-assisted code and an independent reconstruction, not a verified copy
of Obscuro. Stockfish and its NNUE are attributed upstream GPL work, downloaded
separately. The original heuristic remains unchanged. See the fidelity audit and
benchmark report for remaining differences and measured outcomes. Review those
qualifications before presenting this as a research baseline.

## October 20, 2026 — native enumeration and clock-aware extension

Tool: OpenAI Codex.

Assistance: implemented an original C++ bitboard enumeration/observation backend
and Python adapter; compared it against the official rules and the Python
enumerator; corrected searched repetition's en-passant semantics; moved protocol
observation work onto the charged turn; added a separate Fogitos extension with
adaptive search allocation, transactional belief reduction, explicit depletion
and heuristic fallback; ran historical replays and fresh paired games.

The native backend is original project code, not copied Stockfish code.
Stockfish remains a separately built upstream dependency. The research bot's
resource reductions are deviations from Obscuro and are logged as such.
Runtime measurements are local experiments, not arena performance or evidence
of equivalence to the authors' implementation. No bot was uploaded or activated
in this phase.

## October 20, 2026 — checkpoint recovery and search profiling

Tool: OpenAI Codex.

Assistance: checked official Stockfish integration documentation; profiled
fixed-round private-history searches; replaced exhaustive terminal move-list
generation with an equivalent first-move existence check; implemented native
belief checkpoints and bounded recovery by replaying private observations and
own moves; added transactional, protocol-phase and integration tests, controlled
replay comparisons and fresh subprocess matches.

The recovery experiment is an explicit approximation and is disabled by
default. It does not generate arbitrary replacement boards or consult the
referee's hidden board. Improved consistency does not establish accurate
posterior beliefs or higher playing strength. Both bots remain hybrid
Python/C++ implementations, and no new arena upload or activation was performed.

## October 20, 2026 — complete C++ port

Tool: OpenAI Codex.

Assistance: ported the Python search and adaptive controller to standalone C++17,
including PCFR+, perfect recall, order-two tree reuse and gifts, root gadgets,
parallel leaf expansion, purification, visible fallback, and checkpoint recovery.
Implemented direct Stockfish UCI process management with bounded reads and
process cleanup after interruption. Preserved the Python implementation for
differential testing, added analytical and private-history comparisons, and ran
native protocol games and memory/undefined-behavior checks.

This is a port of our independent reconstruction, not the authors' source.
Different random generators and asynchronous scheduling prevent bitwise equality
of complete searches. The paper-fidelity limitations remain documented. Native
assets are built locally; no arena upload or activation is part of this work.

## October 20, 2026 — belief sampling and opponent exploitation study

Tool: OpenAI Codex.

Assistance: read Obscuro, depth-limited imperfect-information solving, DSMCP,
and PSRO research; implemented optional king-stratified sampling and retention,
an immediate-risk guard, and a forced queen-probe opening. Ran 80 local
official-referee games, including a fresh-seed confirmation and clock checks,
plus 96 offline reconstructions of recorded private histories. Added frozen
source/binary provenance, game forensics, coverage diagnostics, and a compressed
archive of the complete experimental evidence.

Hidden referee boards were used only for offline evaluation. No candidate
established an improvement over the incumbent, and no experimental option was
enabled by default. These local results are not arena Elo estimates. The report
records timing confounds, small-sample uncertainty, negative results, and
unvalidated research hypotheses. No arena upload or activation was performed.

## October 20, 2026 — opponent beliefs and information-aware continuations

Tool: OpenAI Codex.

Assistance: implemented a bounded opponent-policy particle filter and uniform
ablation, compatible-state recovery between two trackers, threat-pattern
retention, and short continuation evaluations with common actions across
indistinguishable observations. Added prediction scoring, matched-history
retention audits, interleaved match plans, a fixed confirmation selection rule,
and post-game auditing of overridden moves. Consulted Obscuro, depth-limited
imperfect-information solving, and DSMCP papers; these prototypes are original
project extensions rather than reproductions of those other algorithms.

The visible-only model is hand designed; it was not trained on private referee
boards. Referee truth and actual-board counterfactual consequences are used only
by the offline evaluation tools. Results, limitations, and the final configuration
decision are recorded in the knowledge study report.

A concrete continuation loss motivated one additional revision: reject a
proposed override when its sampled immediate king-exposure rate exceeds the
original search move's rate. The threshold was fixed before a new validation
plan, including a direct comparison against ungated continuations. The AI also
added offline replay audits that distinguish actual overrides from rejected
proposals and compare their immediate consequences on referee truth. Those
truth labels are never exposed to the playing bot and do not establish full
counterfactual game outcomes.

Completed 128 games, 32 matched-history retention reconstructions, and four
loss-position reconstructions. All 62 local tests and native undefined-behavior
checks passed. No challenger established a strength improvement, so the default
remains unchanged. A state-by-state safety veto is a documented future
hypothesis, not an implemented or validated result of this study.

## October 20, 2026 — public arena scouting and opening ablations

Tool: OpenAI Codex.

Assistance: read the official public API documentation, inspected replays in
the browser from player and true-state perspectives, and collected the newest
16 games per color for each of the top four current bot versions. Deduplicated
the sample to 110 games, reconstructed all boards, compared openings under
identical private observation histories, and analyzed hidden-attacker endings.
No team token or private opponent source code was used.

Implemented default-off first-move d4 and c6/Nf6 opening experiments, with
independent seeded randomness, legal-action checks and search-tree reset on
override. Ran a predeclared, interleaved 16-game local screen with matched-color
controls and frozen code. Neither variant met the advancement threshold, and
the incumbent remained unchanged. All 62 tests and native undefined-behavior
checks passed. Public tactics also motivated two offline private-history
reconstructions through our tracker; those do not reproduce the arena teams'
internal beliefs or establish how our full bot would play those histories.

Preserved public replays, local games, diagnostics, source hashes and negative
results. Set up a daily review in this thread, reporting useful new findings.
No bot was uploaded or activated. See the public arena scouting report for
sample limitations, tactical examples, and experimental results.

## October 20, 2026 — search allocation and learned leaf evaluation

Tool: OpenAI Codex, including three explicitly authorized research subagents.

Assistance: designed and launched color-paired root-budget and threat-search
experiments; implemented default-off information-set expansion priorities and
a fitted sampled-state leaf evaluator; built grouped train/validation/test
splits, equal-game-weighted fitting, calibration and nonfog controls, public
replay distribution checks, and runtime diagnostics. A structural feature audit
removed a duplicate predictor from the full-model fit before held-out metrics
were inspected. The original fit is retained as a superseded artifact.

Added serialization for compute-heavy work, model-file hashing, frozen
source/binary consistency checks, native fixtures, and default-path comparisons.
The integrated implementation passed 65 tests and eight fixed-work default-parity
decisions. Match screens are still running; this entry records implementation
and experimental design, not an established improvement. Full referee states
are offline training/evaluation inputs. Live inference uses sampled search
hypotheses and does not receive referee truth.

The user explicitly approved a separate research follow-up every 30 minutes.
It continues local experiments under the declared selection rules and reports
meaningful findings. No experimental feature was enabled by default or uploaded
to the arena. See the search and value study for limitations and current status.

The corrected evaluator passed its predeclared offline gate and entered a
24-game prospective screen. Its held-out prediction gains have intervals that
include no improvement, and visibility-specific benefits were not established
locally. Four trainer checks and 11 final native integration checks also passed.
Frozen coefficients, nonfog/calibration controls, complete feature tables, and
finished game pairs are preserved in the study archive. One match driver paused
only between completed pairs to give short model checks access to the machine,
then resumed without discarding games or changing the plan.

## October 21, 2026 — public scouting follow-up

Tool: OpenAI Codex.

Assistance: collected 28 new public replays from the top four active versions,
balanced by color and win/loss cells, with sequential paced requests and cached
IDs. Replayed every board, compared private-history opening choices, recorded
clock and visibility descriptors, and inspected two endings in the browser.
An offline reconstruction with the frozen incumbent retained all 18 feasible
states in a short invisible-queen case, including truth; five moves had no
immediate losses across that exact set. This is a diagnostic, not a strength
result or a reproduction of the arena opponent's internals. Heavy analysis
and the native probe acquired the shared compute lock. No new playing flag,
default change, timed match batch, or arena upload was made by this follow-up.
