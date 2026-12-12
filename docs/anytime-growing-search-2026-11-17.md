# Anytime growing search

The user asked why a search should stop at 608 iterations and lose work at a
deadline. The preceding deadline-refinement experiment removed that stopping
condition and retained a fully checked decision, but did not change any moves:
it mostly repeated equilibrium updates on the same approximately 8,000 nodes.

This separate prototype spends the same turn allowance growing the tree. It
keeps 128 sampled roots, the same belief, evaluator and compiled solver. It
removes the expansion-count stop, uses the existing unrestricted leaf selection
when the restricted selector has no leaf, and retains a 262,144-node memory
failsafe. The memory ceiling is not a requested amount of work. At a completed
policy checkpoint, a changed leading action triggers another complete decision
check; the previous checked decision survives if that check is interrupted.

Expansion is now evaluate-before-publish. Previously the native engine added
children before Stockfish evaluated them. The new path performs the cancellable
evaluation first. Only after it finishes does one small transaction expand the
node and seed all its values. Deadline checks occur before and after that
transaction. Capacity, finite-value and maximum-successor checks remain in
place. Unexpected integrity errors still fail rather than being silently ignored.

This does not claim unlimited storage or safe cross-turn regret reuse. The
private history and belief enumeration cursors persist. The search tree remains
local to the current turn; conditioning and reusing it after a new observation
is a separate problem. Finite belief pruning still loses hypotheses.

## Local development result

All 16 reused private histories completed in four arms: disabled, fixed-tree
anytime, fixed-tree with staged expansion, and growing anytime. These are
development fixtures, not held-out strength validation.

| Arm | Median nodes | Median iterations | Median decision seconds |
| --- | ---: | ---: | ---: |
| Disabled / original 608 target | 7,952.5 | 608 | 0.502 |
| Fixed-tree anytime | 7,952.5 | 27,627 | 4.384 |
| Staged expansion, fixed ceiling | 7,952.5 | 27,478 | 4.385 |
| Growing anytime | 50,205 | 1,134.5 | 4.398 |

Every decision stayed within its original allowance, with no errors, incomplete
guards, evaluator restarts or hard kills. All disabled semantic outputs matched
the archived parent. Staging alone changed no moves. Growth added nodes on all
16 cases and changed four moves; this does not establish that they improved.
The longest measured atomic expansion took 2.07 ms.

Ten native tree pairs matched exactly, including 80 subsequent equilibrium
comparisons. Injected expiration during evaluation and immediately afterward
left the old tree unchanged. Expiration between expansion and seeding left a
fully seeded tree. Capacity refusal also preserved the original tree.

The V1 harness failed because it compared guard elapsed seconds for exact
equality across separate invocations. Its first disabled decision matched all
semantic fields; no candidate decisions ran. V2 excluded only that elapsed-time
field, preserving the failed run and keeping all semantic comparisons exact.

Three additional actual-controller fault injections passed on the Mac source:
a failed newer material guard, cancellation of the next Stockfish evaluation
after a checked decision exists, and whole-turn expiration immediately after
that decision. All returned the checked `d3b5` from iteration one; the guard
test had continued to 1,238 iterations first. The whole-turn case explicitly
reported `search_checkpoint` and the deadline exception. None restarted or
killed Stockfish. Evidence is under
`results/anytime-growth-faults-mac-2026-11-17-v1`; these are artificial fault
checks, not gameplay results.

Evidence:

- `benchmarks/plans/anytime-growth-mac-2026-11-17-v2.json`
- `results/anytime-growth-mac-2026-11-17-v2/review.json`
- `results/anytime-growth-mac-2026-11-17-v2/expansion-contracts.json`
- `results/anytime-growth-mac-2026-11-17-v2/independent-review.json`
- `benchmarks/compiled_reach/anytime_growth.py`

## Linux qualification

Job `sketch5-anytime-growth-2026-11-17-v1` completed all 64 development decisions
and the native contracts on the immutable Linux backend. Growth reached a median
30,043 nodes / 630 iterations in 4.406 seconds, versus 7,952.5 nodes / 10,964.5
iterations in 4.431 seconds for fixed-tree anytime. The same four moves changed.
All checks were complete and on time, with no errors or evaluator failures.
The longest atomic expansion took 4.55 ms. Independent review checked 135 local
pins and all 64 decisions. THP was disabled, with one pinned four-CPU lane,
an 8 GiB process limit and source/compute ownership.

The job then failed during packaging because the builder had not created the
intermediate `fixed` directory. No wire test or game had started; the complete
diagnostic and partial fixed archive remain preserved. The directory-only V2
plan was uploaded but never launched.

Before packaging, an additional actual-controller fault test expired the clock
at a new `d4c5` commit while the saved checked choice was `d3b5`. The returned
move was correctly `d3b5`, but the last commit record and risk evidence still
described the newer attempt. `growth_publication_repair.py` restores the saved
check evidence and appends an explicit `fully_checked_checkpoint` record,
preserving the abandoned attempt's log as well. The separate V3 qualification
changes only that rollback runtime, runs all four actual-controller faults and
both standalone wire checks, and then freezes the research packages. It does
not rerun the completed development comparisons or launch games.

V3 completed successfully. All four actual-controller fault tests returned
matching move/check evidence, including the late-commit case. Both standalone
packages passed their launch tests. An independent archive review verified all
manifest entries and that the native engine and Stockfish remained byte-identical
to the frozen parent. Package hashes and receipts are in
`results/sketch5-anytime-publication-2026-11-17-v3/review.json` and
`results/local-anytime-growth-release-review-2026-11-17-v1.json`.

The comparison is 24 fresh balanced-color normal-clock games against fixed-tree
anytime, and 24 against frozen Fogitos v5, preceded by eight short-clock safety
games. Games V1 stopped during input verification before any bots or games:
the locally written audit was under a server-owned results path intentionally
excluded by the uploader. V2 uploads the identical receipt under a local-evidence
path, preserves V1, and registers fresh seeds 131717801–802 for safety and
131717901–912 for normal games. Bot packages, clocks and executable gates are
unchanged. Inherited narrative fields were corrected before V2 launch to describe
this study rather than the old 608-pass experiment.

Job `sketch5-anytime-growth-games-2026-11-17-v2` acquired its compute lock under
supervisor 469788. Up to 24 four-CPU lanes are allowed, with eight safety games
first, four shared startup slots and a 100 GiB aggregate RSS watchdog. Strength
remains unproven. Both complete 24-game cells must earn at least 15 points with
zero forfeits and clean audits to advance. No default or submission has changed.

## Short-clock failure and standby-first repair

V2 finished all eight safety games (2 wins, one draw, five losses), then stopped
as required. No game ended in a forfeit, but **all eight failed the required
king-check audit**. Growth scored 1.5/4 against fixed and 1/4 against v5. These
failed short-clock games are not strength qualification.

The logs identify 57 growth decisions and 21 fixed-anytime decisions with an
incomplete required king-risk scan. A typical turn had an 0.81-second allowance.
Its first solver pass attempted the full material guard, spending 0.52–0.61
seconds before cancellation. No fully checked decision was saved because the
optional guard was incomplete. Final processing then repeated the stages and
overwrote the earlier king table with “not enough reserve.” This is a real
scheduling defect, not an exemption needed in the audit.

`quick_standby.py` changes the order in a new opt-in source copy: extract the
policy, perform the independent king-risk scan, check immediate royal capture
and legal moves, and save that complete required-check decision before optional
material/catastrophe refinement. The saved record says `king_checked_policy`;
it does not claim those optional material checks completed. Normal final guards
still run, and an unfinished attempt restores the earlier move and evidence.
The same 128 roots, evaluator, search clock and memory ceilings remain.

The separate qualification protocol is
`benchmarks/plans/sketch5-quick-standby-2026-11-17-v1.json`. Twelve private
histories extracted from the failed games are consumed regression cases, each
run with old/quick scheduling and fixed/growing search. They reconstruct beliefs
from the private transcript and do not claim to reproduce the exact live
enumeration cursor. No referee boards are passed to decisions. All quick
required king checks must complete on time; at least eight searched cases per
quick arm, a reproduced old failure, immutable checkpoint/default-off tests,
four injected faults and both package launch checks are required before fresh
games can be registered. Original V2 results remain preserved.

The quick-standby qualification passed all 48 decisions (12 histories × four
arms), including zero incomplete required king checks in either repaired arm.
Each old arm reproduced 11 failures in 12 cases. Median solver iterations rose
from one to 70.5/71 with median elapsed time falling from 0.800 to 0.795 seconds.
These histories were selected from failures, so this is a regression-test result,
not an estimate for normal games. All four forced interruptions passed. Both RC2
standalone packages passed their launch checks. Independent review verified 173
locally available source/input pins, all decisions, all archive manifest entries,
and unchanged native engine/Stockfish bytes.

Qualification V1 had a reporting-only failure after its first eight decisions:
the exclusive evidence writer could not rewrite a progress file. V2 copied those
exact outputs and continued only untested cases, using identical generated source
and distinct progress receipts. No decision was rerun.

The RC2 game protocol is
`benchmarks/plans/sketch5-anytime-growth-games-2026-11-17-v3.json`, with safety
seeds 131718301–302 and normal seeds 131718401–412, both colors versus each
control. Both anytime arms now share standby-first scheduling. Required king
checks, clock audits and the two 15/24 advancement gates remain unchanged.

RC2's eight safety games ended without forfeits: 4/4 against fixed-tree anytime
and 2/4 against v5. Seven passed immediately. One was rejected because the old
protocol-audit helper still asserted an 8,192-node limit, although this study
explicitly allowed 262,144 growth nodes. The offending decision had 8,278 nodes
and used 177 MB of virtual memory. A narrowly scoped audit now uses the declared
growth ceiling while retaining every clock, memory, private-history and required
king-check assertion. Independent re-audit passed all eight games and pinned 138
original evidence files. No bot code changed and no game was replayed.

The V4 continuation imports all eight exact safety records, retaining the old
failure report and execution status alongside the new audit receipt. It plays
only the original 48 unplayed normal games with unchanged RC2 packages, clocks,
seeds and thresholds. See
`benchmarks/plans/sketch5-anytime-growth-games-2026-11-17-v4.json` and
`results/local-anytime-safety-reaudit-2026-11-17-v1.json`. These safety scores are
not normal-clock strength evidence.

## Deadline preservation and an observed readout conflict

The user's intended contract is to spend a time allowance on useful work and
retain completed results when that allowance expires. RC2 removes the 608-pass
and expansion-count stops. It preserves a current-endpoint king-checked move,
completed solver state and completed guard calculations within the turn.
Interrupted belief enumeration resumes from its existing cursor; the private
observation/action ledger survives. Stockfish's existing bounded position and
child-value caches also persist within the game. These are distinct from the
search tree, which this experiment still rebuilds between moves. An unfinished
child-evaluation batch is not a completed result, and this patch does not make
it resumable. Finite belief/tree/cache memory limits still apply. Thus the
implementation prevents losing the usable decision at a deadline; it does not
claim to preserve every sampled board or every search calculation forever.

A postgame example shows why storing analysis is only part of the problem.
In `population-fixed-131718409-black`, at ply 45, growth had 12 search roots,
including the actual board, and completed 684 solver iterations on 20,962 nodes
in 3.572 seconds. Its checked policy selected `Qh5xd1`, capturing a rook. The final
material check changed that to `Nf5xg3`, capturing a pawn. White then played
`Rd3-d8`, Black's only actual immediate escape was `Rh8xd8`, and `Rd1xd8`
left no safe move for the black king. The hidden bishop on b6 covered d8.

That exact nonterminal rook sequence and final trap exist in 6 of the 12 recorded
private roots. On the referee board the earlier queen capture removes the
second rook and attacks White's king on g1; the recorded `Rd3-d8` response would
then immediately lose for White. This verifies a concrete conflict between
search and the final heuristic, not that the queen move wins against every
response. The example was selected after a loss, and does not justify changing
the running candidate. Earlier material-guard and exchange experiments were
mixed or negative, so a successor needs a matched comparison on fresh positions
and games rather than a blanket inference from this example.

Evidence: [terminal-aware private-root and referee reconstruction](../results/local-anytime-rook-trap-2026-11-17-v2.json),
[read-only completed-game reviewer](../benchmarks/compiled_reach/review_quick_matches.py).
The V1 sequence receipt checked move legality; V2 additionally stops on terminal
king exposure. Both remain archived. No bot decisions were rerun or changed.

## Completed normal-clock comparison

The V4 worker completed at 20:01:51 UTC on November 17. Its 48 normal games
finished with zero forfeits or operational failures. The independent closed-game
review replayed all 56 games including the eight inherited safety records,
verified 112 launches and 1,129 available input/evidence pins, and passed every
private-input, move, clock, required king-check and checkpoint-publication check.

| Growth RC2 opponent | Points | W/D/L | Paired descriptive 95% interval |
|---|---:|---:|---:|
| Frozen Fogitos v5 | 12.5 / 24 | 9 / 7 / 8 | 37.5–68.8% |
| Fixed-tree Anytime 128 RC2 | 13 / 24 | 10 / 6 / 8 | 33.3–75.0% |

Neither meets the registered 15-point threshold. No confirmation or default
change follows. Both research packages and all negative evidence remain frozen.
These small screens do not establish a strength gain or prove exact equality.

In the direct fixed-tree comparison, growing search used a median 23,529 nodes
and 753 iterations in 3.703 seconds per searched decision. Fixed-tree search
used 7,944 nodes and 11,390.5 iterations in 3.717 seconds. Both had a median 128
roots. Against v5, growth used 23,185 nodes / 748 iterations / 3.650 seconds,
while v5 used 7,470 nodes / 576 iterations / 2.217 seconds, with 32 median roots.
These are on-policy descriptive medians over different positions, not paired
speedups. Nodes count positions below the search roots, not additional sampled
belief boards.

Growth returned a previously checked decision after interrupted later work on
702 of its 2,301 normal-game decisions. All searched decisions passed required
king checks. There were 27 zero-current-belief emergency decisions. Only two of
its 16 losses ended on such an emergency; the other 14 ended with the immediate
danger represented in at least one search root. Fourteen losses were already
behind on material at the final decision. Missing support and exhaustion still
matter, but neither explains all these losses.

Representative wins also retained belief: in `population-frozen-131718401-white`,
White converted a nine-point material lead by routing its rook d2–d1–f1. Black
could not see the rook on f1 before its fatal Ke7–f8, although 7 of Black's 32
roots represented immediate danger. In `population-fixed-131718411-black`,
Black moved its rook g8–g2 with a hidden queen on d2 supporting it; White captured
that rook with Kh1xg2 and lost. These examples describe realized private-view
play and do not attribute the wins to tree growth alone.

The final material heuristic redirected 126 candidate moves; catastrophe pruning
redirected 31. The rook-trap example above exposes one harmful conflict, while
the winning examples also contain redirects. A useful next bounded comparison
is to test whether the time-budgeted solver's completed policy should have the
final say over these shallow material replacements, retaining legality, direct
king capture and the independent king-risk check. This must be a separate
opt-in package with fresh games, not a retroactive change to RC2. Earlier guard
corrections did not establish general strength, and this example is development
evidence only. No successor protocol or job is registered yet.

Evidence: [final score](../results/sketch5-anytime-growth-games-2026-11-17-v4/review.json),
[independent audit and all private-perspective loss analyses](../results/local-anytime-games-review-2026-11-17-final.json),
[frozen protocol](../benchmarks/plans/sketch5-anytime-growth-games-2026-11-17-v4.json).
