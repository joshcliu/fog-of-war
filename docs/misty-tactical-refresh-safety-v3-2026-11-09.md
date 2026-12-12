# Tactical refresh safety V3 after the reviewed host stop

## Completed result, reconciled November 11

The original V3 worker completed all 16 safety games on November 10 at 21:47 UTC.
Its independent terminal review passed 541 input pins, four generated artifacts,
all clocks and transaction checks, with zero candidate or opponent forfeits.
The complete private-history review is preserved alongside it. Earlier launch
and pending-status paragraphs below describe the preceding preparation period.

| Candidate | Short clock, 30+0.2 | Normal clock, 180+2 |
| --- | ---: | ---: |
| B: tactical refresh | 2/4 | 0.5/4 |
| A+B: controlled growth plus refresh | 3/4 | 1/4 |

These are safety samples, not full strength screens. B had zero emergency
decisions in both blocks; A+B had seven short-clock and eight normal-clock
emergencies. Passing safety qualifies a separate experiment but does not establish
improvement. No 24-game screen, confirmation or promotion followed. The user's
November 11 instruction reopens this research route; preserve these outcomes
and investigate the retained variants before implementing duplicates.

Evidence: [terminal review](../results/sketch5-tactical-refresh-safety-2026-11-09-v3/terminal-review-v3.json),
[private-history review](../results/sketch5-tactical-refresh-safety-2026-11-09-v3/private-review-complete.json).

V2 stopped before game15 at06:06:09UTC after its bounded host-readiness window.
The last sample had load733.6 and CPU pressure60.96%, above unchanged limits
of192 and10%. The configured15-minute window admitted44twenty-second samples;
loop overhead prevented another full sample. The worker released its compute
lock and exited1. No pending game process was launched.

All14completed games are preserved. B scored3/4at30+0.2and0.5/3at180+2;
A+B scored3/4and2/3. Both sides had zero forfeits. The independent stopped audit
verified529source pins,4generated routes, every started process and every closed
decision. Its `passed` means the failure accounting passed, **not** the safety
gate. No strength score, selection or promotion follows.

The audit also exposed two assumptions in the prepared terminal reviewer:

- It required `error is None` for every move, rejecting two explicitly handled
  parent deadlines: one retained completed-policy move and one legal emergency.
  Both were within their allocated time. Unknown errors remain disallowed.
- It omitted the controller's tagged opening-book path. One parent Nf3 atply4
  came from `opening_book:pre`, with no search roots or solver iterations.

The original reviewer remains unchanged. V3 adds a separate pure decision
contract and terminal reviewer. Five actual private telemetry categories are
frozen as development fixtures, selected as the first occurrence of each source
and error category across the complete fourteen-game ledger. Before games, the
remote contracts verify their source hashes and exact rows; accept the legitimate
paths; reject47corruptions; and retain the original eight transaction fixtures
and80transaction corruptions. No game or engine is replayed by those contracts.
AST review is the only local source validation; the remote contracts have **not**
run yet.

V3 is a separate full16-game safety run. Candidate seeds73640101/02(short) and
73640201/02(normal) are fresh, with both colors and interleaved B/AB arms;
parent seeds retain the+1,000,000offset. Original played and unplayed allocations
are not reused, and V2 scores are not pooled. The exact binaries, libraries,
Stockfish,32roots,8192nodes, belief caps, flags, clock formula, physical cores,
memory, host eligibility,900second per-admission and5400second cumulative waiting
limits remain unchanged. There is no engine rebuild or feature tuning.

Protocol: `benchmarks/plans/sketch5-tactical-refresh-safety-2026-11-09-v3.json`
Runner: `benchmarks/misty_tactical_refresh/game_study_v3.py`
Terminal review: `benchmarks/misty_tactical_refresh/game_review_v3.py`
Input pins:541. No automatic strength launch or confirmation.

The unchanged game referee audits each actual move. The independent terminal
review validates source-specific decision paths and requires all16games before
passing safety. The three-arm72-game screen registration is redirected to this
new gate; it still requires an idle worker, passed independent safety/private
reviews and a fresh protocol. No24-game strength run is registered or launched.

Latest read-only host sample at06:11:22UTC remained ineligible (load627.8,
CPU pressure59.01%). Source upload is separate from permission to execute:
launch is deferred until a fresh resource snapshot no longer shows overload,
and the worker must still pass its original three consecutive admission samples.
No sources owned by another worker are changed, and no admission rule is relaxed.
