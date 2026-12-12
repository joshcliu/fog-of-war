# Defensive work and missing threats — November 1, 2026

The instrumented V5 live diagnostic finished eight short-clock games with five
wins, three losses, zero forfeits, zero emergencies and zero overruns. It did not
reproduce the original 5.33-second delay. Its scores are diagnostic only. V5's
previous safety failure remains, and no strength screen is authorized by these
results.

131 of 214 decisions had incomplete defensive guards. That suggested a cheap
immediate king-safety check might rescue useful search results when expensive
material checks cannot finish. We tested the premise through a preregistered
saved-position audit, rather than changing a bot and attributing wins to it.

## Audit

Protocol: `benchmarks/plans/sketch5-misty-guard-audit-2026-11-01-v1.json`.
Output: `results/sketch5-misty-guard-audit-2026-11-01-v1`.
Sketch5 completed the audit successfully in 1.51 seconds under the existing locks
and resource profile. No bot search or new game ran.

We examined the last six decisions in each of the three live losses, the first
live winner of each color, and the previously reviewed V5 first safety loss:
36 saved decisions total. For every privately legal move, we computed immediate
king exposure across the saved search roots. Roots must match every visible square.
Only after recording these fractions did we inspect the referee board for audit.
Fractions are descriptive counts, not calibrated posterior probabilities.

**At none of the 36 decisions did another move have strictly lower king risk
over the same saved roots.** A same-root safety override therefore has no positive
mechanism evidence from this audit. It would be misleading to attribute all
losses to cancelled defensive checks.

| Ending | Private-root evidence | Post-decision truth audit |
| --- | --- | --- |
| 1201102 Black, ply 41, Kg8-h8 | All three worlds mark every legal action unsafe; both guards finished | No immediate escape existed |
| 1201102 White, ply 22, Bd2xc3 | All 32 searched worlds mark the chosen move safe; guards cancelled | The actual hidden rook on d8 attacks Kd1 after Bd2 moves. b2xc3 and Kd1-c1 avoid immediate king capture. Actual placement absent from roots |
| 1201104 Black, ply 43, Bf5-h3 | Two worlds disagree; the chosen move and Kg8 both have 50% immediate risk; guards finished | Kg8 is the only immediate escape in the actual world, which is present in the roots |
| 1181101 Black, ply 91, Kf8-g8 | Chosen move uniquely minimizes sampled risk at 3/32; guards cancelled | Actual hidden queen on g3 punishes it. Actual placement absent from roots |

The two winning endpoints have zero immediate danger for the selected moves.
A hypothetical escape is not evidence that the game would subsequently be won.
The audit uses selected historical endings and cannot estimate general frequency.

## Next bounded hypothesis

The promising question is whether the larger *current belief* contains decisive
threats absent from the 32 search roots, and whether checking them can finish
within the existing commit budget. Existing Misty guards already sample up to
1000 belief worlds, but interleave king danger with recursive material exchange
work; an interrupted pass cannot publish a complete risk comparison.

First reconstruct broader current support on the private histories above and
newly declared validation histories, with bounded work and honest partial versus
exhaustive labels. Compare independent samples of up to 1000 worlds with the saved
search roots. Do not reconstruct from referee truth, tune a sample size to win
these positions, or interpret uniform retained samples as true probabilities.

If broader support reveals useful distinctions, implement a native scan of
immediate king danger separately from static exchange. Validate it against the
official Fog of War move rules, including castling into attack, en passant,
promotion, king captures and pinned pieces. Stop inside the scan at a shared
deadline; publish only a completed comparison and otherwise retain the prior
move. Keep sample selection independent of search RNG and do not alter beliefs,
root count, Stockfish depth or total clock allocation.

Only then specify the exact move-selection rule and reserve allocation, freeze
the candidate, and register fresh diagnostic/safety/screen seeds. A fast risk
scan alone is not a playing-strength result. Over-defense, equal-risk worlds,
missing true states, and the unresolved rare timing delay remain explicit risks.
There is no new candidate or game dispatch from this design, and defaults and
paused automations remain unchanged.

## Broader-belief result

The registered broader audit reconstructed all eleven targets exactly from saved
complete private checkpoints, without retention or deadline failures. Rebuilt
cardinalities matched the original complete beliefs and contained all saved
search roots. The audit finished in 28.55 seconds. No new game or search ran.

In 1201102 White at ply 22, the chosen Bd2xc3 exposes the king in 4/435 worlds;
b2xc3 and Kd1-c1 have zero immediate risk across all 435. The 32 search roots had
missed every dangerous world. In 1181101 Black at ply 91, broader support changes
the comparison from 3/32 risk for the selected Kf8-g8 to 21/215; Rc3-b4 and Rc3-c5
have 16/215. In the additional historical position 1181102 Black at ply 83, three
king moves have zero risk while the chosen action has 1/31. These alternatives
also avoid immediate capture in the retrospective actual-board audit.

The other eight targets do not gain a strict risk distinction. Reconstructed
beliefs range from 2 to 99,891 worlds; samples are capped at the existing guard
limit of 1000. The actual placement can be absent from that sample. No fraction
is claimed to be a calibrated probability, and no hypothetical escape is scored
as a win. The Python scan alone took up to 558 ms.

## Native implementation result

An isolated native API computes legal-support and immediate-king-danger counts
for each supplied action. It uses the pinned Fog of War move rules, checks a
shared deadline inside its loops, and returns no table if interrupted. It has no
search side effects and consumes no RNG. It is initially unused by the bot.

The remote diagnostic passed 170 synthetic comparisons covering castling through
and into attack, en passant, promotions, royal captures and pinned attackers, plus
131,053 private world/action comparisons. All counts matched the official-referee
Python oracle. Zero-budget and mid-scan cancellation discard incomplete counts;
input bounds and subsequent-call independence passed. Across 55 sequential timed
scans, median time was 0.714 ms and maximum was 15.50 ms, below the registered
20 ms gate. Two 32-root/eight-iteration probes exactly matched frozen V5.

Protocol: `benchmarks/plans/sketch5-misty-native-king-risk-2026-11-01-v1.json`.
Output: `results/sketch5-misty-native-king-risk-2026-11-01-v1`.
These tests prove the measured mechanism, not a playing-strength gain.

## Registered candidate V6

The opt-in `--bounded --king-guard` candidate computes an independent sample of
up to 1000 current belief worlds after search extraction and before expensive
material checks. Sampling uses its own fixed RNG; deep search stays at 32 roots.
The native scan receives at most 20 ms from the existing commit allowance and
keeps the 10 ms publication reserve. No extra turn time is added.

After ordinary guards and policy hooks, retain the chosen move unless it has
positive sampled king risk and there is an alternative supported in every sampled
world with zero king risk and a search value within 0.2 of the best privately legal
action. Pick the highest-value eligible alternative; use UCI order only for ties.
No override is made for an incomplete/stale table, missing value, or equal
nonzero risks. The existing 0.2 value band is preserved rather than fitted to
the reviewed games. The nonzero-risk improvement in 1181101 is deliberately
outside this conservative rule.

Protocol: `benchmarks/plans/sketch5-misty-king-guard-2026-11-01-v6.json`.
It requires policy/oracle tests, eight matched private decisions at 30+0.5 and
180+2 (at least six completed guards, no emergency regression or overruns), and
two default-off parity probes. Only then may eight fresh safety games and a
24-game normal-clock screen run. Seeds begin at 1231101, 1231201 and 1231301
for safety, screen and conditional 100-game confirmation respectively. The usual
15/24 screen and 60/100 paired-confidence standards still apply, followed by
independent replication and opponent checks. No default or automation changes.

The rare earlier timing failure remains a risk and still triggers a stop if it
recurs. Broader defensive sampling can over-defend or steal time from material
checks; those are reasons to measure the complete candidate, not assume success.


## V6 integration and access update — November 2

The isolated build and all eight full private-decision checks passed. Every
independent guard completed; there were zero emergency decisions and zero internal
budget violations. Guard work took 0.27–7.19 ms. Two controlled equal-value
fixtures exercised the intended override; none of the eight actual search decisions
changed. In 1181102 Black, ply 83, the three zero-risk moves scored approximately
0.45–0.55 below the best search value, outside the locked 0.2 value margin. The
scan detects that danger, but the current conservative policy does not avoid it.
This is a limitation to audit, not a reason to retune an active experiment.

The first default-off parity pair matched. At the last fetched remote checkpoint
(November 1, 22:28 UTC), the second was still in progress. The next status and
fetch attempts on November 2 failed because the authenticated SSH session expired.
The detached job may continue; no game score is verified from the local snapshot.
The current sources match all 186 locally present protocol hashes; seven pinned
runtime artifacts are remote-only or unfetched. This local check is not a new
remote provenance certification. See the saved `local-review-2026-11-02.json` in
the V6 output. Resume by fetching the same job, never by dispatching a duplicate.


## A known threat versus a valuable capture

A closer review of 1181102 Black, ply 83, separates risk selection from missing
belief coverage. Both diagnostic clock settings searched all 31 exact worlds.
Every world has a white rook on d6; one also has a hidden white pawn on c5.
Ke6xd6 (UCI `e6d6`) wins the rook but allows immediate king capture in that one
world. The three zero-risk king retreats leave the rook alive. Both original
defensive guards completed; the new guard also completed and kept the capture.
The replay audit confirms that White had just played Rd5-d6 and the game ended
as king-capturable after Black took it. That outcome is retrospective evidence,
not information available for deciding.

The root value of the capture was about -0.360; retreats were -0.810 to -0.909,
well outside V6's 0.2 band. The pinned evaluator converts centipawns through
`tanh(cp / scale)` and the search aggregates bounded values; these values are
not calibrated win probabilities. Likewise, 1/31 is a support frequency, not
proof of a 3.2% real risk. This case therefore does not show that increasing
belief size or completing guards alone would solve the decision. It motivates
reviewing risk/value calibration or opponent-conditioned belief weights if the
current experiment's outcomes support that direction. Immediate survival by
retreat is not proof of a higher eventual win rate. Keep V6 fixed and do not tune
against this historical loss. Source hashes and exact counts are saved in
`capture-tradeoff-review-2026-11-02.json` in its output directory.


## Completed V6 safety and next diagnostic — November 2

Access was restored and the terminal job fetched. V6 completed eight short-clock
safety games with six wins, one played loss and one startup forfeit. All clock
and memory audits were clean; the 163 accepted candidate decisions included
three completed guard overrides and two commit-deadline emergencies. The final
startup failed waiting for `uciok`: our internal four-second handshake timer
killed Stockfish, before the official 15-second initialization deadline. This
identifies the failure location, not why the child was slow or unresponsive.
Both default-off parity comparisons passed. The study stopped without a normal
24-game screen. Preserve the failure and do not interpret 6/8 as strength proof.

A separate frozen-source diagnostic is preregistered as
`benchmarks/plans/sketch5-misty-startup-trace-2026-11-02-v1.json`. It records UCI
traffic, pending buffers and owned child scheduling state on 64 fresh serial
starts, alternating colors, with no retries or threshold changes. Success and
stalled fake-UCI fixtures check the instrumentation. It also audits the three
actual guard overrides and two emergency decisions from saved private evidence,
then uses referee boards only to check immediate consequences. No new scored
games or candidate changes are part of this diagnostic. A failure to reproduce
the startup delay cannot retroactively pass V6's gate.


The first startup trace was invalid: a diagnostic callback named `name` collided
with the stage-name field and raised TypeError before launching Stockfish on all
64 attempts. These are instrumentation errors, not 64 engine startup failures.
The failed trace and source are preserved. V2 renames the parameter, exercises
the exact stage callback in its fixtures, and stops immediately on unexpected
exceptions instead of treating them as natural startup failures. It uses a new
output and fresh diagnostic seeds; the frozen bot remains unchanged.

The independent saved-game audit completed successfully. None of the three
king-guard overrides avoided an immediate capture in the actual board, although
each reduced the recorded sampled risk to zero. The played loss's searched
`c1e3` and emergency `a2a3` were both immediately unsafe in the actual board.
Therefore neither the six wins nor that loss can be causally attributed to the
new guard or deadline fallback from this evidence. Preserving completed decisions
is still a correctness/quality issue; it is not a demonstrated rescue of that loss.


## Deadline contract repair V7 — preregistered, not yet validated

The corrected startup trace completed 64 valid starts with zero failures
(median 0.783 seconds; maximum 0.950 seconds). The earlier stall remains
unexplained and is not erased by this non-reproduction.

V7 changes the deadline contract, while keeping V6's strategic settings fixed.
Initialization gets one shared 13-second UCI/ready allowance within the unchanged
15-second referee limit; there is no retry. In-game restarts still obey the
current turn deadline. A completed legal action is checkpointed at extraction
and after completed commit stages. If later optional work expires, the adapter
revalidates the same immutable belief snapshot and action and may publish it,
using only an already-complete king-risk table. Partial guard work, stale records
and illegal moves cannot become checkpoints. No strategic safety guarantee is
implied by preserving a completed action.

Protocol: `benchmarks/plans/sketch5-misty-deadline-contract-2026-11-02-v7.json`.
Regression checks, controlled deadline faults, 32 protocol startups, eight
ordinary private decisions and exact default-off parity gate eight fresh safety
games and a 24-game screen. All earlier failed outcomes remain. Seeds are fresh;
no default, risk margin, game clock or promotion rule changes.


V7's remote build and all pre-game gates passed. Thirty-two real starts completed
within the unchanged referee allowance (maximum 1.144 seconds). All four injected
late-commit cases returned the validated checkpoint, versus four emergency moves
from frozen V6. Eight ordinary private decisions had zero emergencies and zero
internal overruns. Two default-off fixed-work probes matched exactly. The runner
has advanced to its eight new safety games; this is mechanism evidence only.


## V7 safety failure and next timing diagnostic

The fresh safety stage stopped after two games, one win and one loss, with zero
forfeits. White ply 92 preserved a completed searched move (`h2g2`) at the commit
deadline, so that repair operated in live play. The turn nevertheless took
0.859855 seconds against its 0.643469 allowance. Within it, a nominal 5 ms native
belief slice took 248.892 ms, and the independent king-risk preparation took
279.636 ms and discarded its incomplete result. Neither timer records CPU or
run-queue delay, so computation, allocation/GC and scheduling stalls remain
distinct possibilities. Do not attribute this to Stockfish without evidence.
The later ply 102 emergency had zero current worlds, so it is a separate support
problem. No strength screen launched. All failures and unused seeds are retained.

The next diagnostic will replay both saved private histories once with fresh
diagnostic seeds, wall/CPU/scheduling measurements, and GC/late-stack tracing.
It changes no candidate source or limits, awards no game points, and cannot
retroactively pass V7 safety even if the stall does not reproduce.


The frozen V7 private-history trace completed 83 decisions with no internal
overrun and one missing-support emergency. Instrumentation fixtures passed.
The maximum native belief slice was 5.179 ms, sampling 4.316 ms, guard preparation
7.422 ms and native risk scan 3.812 ms. The largest recorded GC pause was 7.480 ms.
Main-thread scheduler run-queue waiting reached 113.988 ms across one whole turn,
but no slow native slice or guard was reproduced. That does not establish the
cause of the original 249/280 ms delays. Fresh diagnostic seeds and instrumentation
also change retained worlds and search work; the missing-support turn shifted
from historical ply 102 to replay ply 94. Neither a rescue nor a regression can
be inferred from that shift. V7 remains failed, no strength games are running, and
the next bounded diagnostic design is live wall/CPU tracing without policy changes.
Evidence: `results/sketch5-misty-deadline-latency-2026-11-02-v1/review.json`.


## Native CPU stall captured in live play

The live V7 trace stopped after six diagnostic games (4W/1D/1L, zero forfeits,
199 decisions, two emergencies). Two exact fixed-work instrumentation comparisons
passed first. In 1271103 White ply 14, `expand_node` consumed 1.188893 seconds wall
and 1.188044 process CPU. The entire decision took 1.748178 seconds against a
0.766091 allowance. Two late Python stacks pointed to the underlying native call
in EqProxy. The whole turn had 27.6 ms run-queue waiting and sub-millisecond GC
pauses; neither explains the native CPU cost. A completed searched action still
survived the late commit.

In 1271101 Black plies 19 and 21, native belief slices consumed 461.554/307.045 ms
wall and 460.680/306.798 ms CPU, with 0.835/0.231 ms run-queue waiting and no GC.
Both turns then had no current support. This is stronger evidence than the earlier
uninstrumented delays: these particular stalls are CPU-bound. It does not yet
identify whether the expensive work is an algorithm, allocation, conversion or
interop cleanup. A separate own-process software CPU profile is preregistered;
no kernel permission changes, installation, retries or new strength games.

Evidence: `results/sketch5-misty-deadline-live-2026-11-02-v1/review.json`.

### Native phase timing diagnostic — November 2

The unprivileged profiler attempt ended before replay: `perf` is absent and the
read-only paranoid value is 4. No install or permission change was attempted.
The separate native-timing V1 protocol instruments an isolated V7 build with
default-off thread-local fixed-size counters in expansion and belief operations.
It compares native bodies with Python call duration after fixed-work parity; up
to two saved private streams precede at most four fresh diagnostic games. It
stops on a captured call over 100 ms, and never launches a strength screen.

Native-timing V1 compiled but could not load because its diagnostic counters
exceeded the static TLS allowance. No parity probe or replay ran. V2 keeps only
a pointer in TLS and allocates its fixed-size counters once before timed work;
all V1 records remain preserved. V2 uses fresh 1300101/1300201/1301101 seeds.

### Coalesced KLUSS hypothesis — November 2

V2 native timers passed fixed-work identity, then completed67 private and147 live
decisions. Four diagnostic games scored2/4, with zero forfeits and five missing-
support emergencies. White1301101 ply20 exposed `set_kluss_keep_from`:1.746s wall,
1.715s CPU. The existing stop detector watched only advance/expand/sample, so it
missed this separate fault and completed all four games. No result clears safety.

V8 preserves graph distances while removing redundant same-observation bucket
scans. Full BFS visits each bucket at its minimum distance; incremental updates
revisit only on a strictly lower emitted distance (a one-visit rule would be
incorrect there). Initial-neighbor calculations and tree edges remain unchanged.
The methods are separate and default off. Dense-clique and native growth tests,
then whole-controller policy/RNG/risk identity, gate fresh safety and normal games.
This is an algorithmic hypothesis, not a claim that it explains all captured stalls.

V8 compiled and passed all pre-game gates. Dense4096-node timing was103.23ms
legacy versus0.714ms coalesced (144.6x in this synthetic comparison only). All384
chess growth checks matched; two full-controller fixed-work runs matched move,
policy,RNG and risk data across frozen/default-off/opt-in. Fresh safety is running.

V8 safety stopped after game1311101Black (win in39plies;0forfeits):19decisions,
four internal overruns atplies1/11/15/17, three retained commits and one absent-
support emergency. Atply17 the native belief slice returned566steps after1.175s
despite a5ms allowance. Native timing/CPU counters were not enabled in this scored
safety run, so the underlying cost remains unknown. No screen or confirmation.

Native-timing V3 adds all native EqEngine entry bodies and forwarding MiMalloc
call latency. V2 missed the KLUSS site because it instrumented only expand and
belief bodies; the new stop detector also covers all native entry wrappers.
This keeps V8 policy/allocator unchanged and requires full-controller parity
before one private history and at most four fresh diagnostic games.
