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
