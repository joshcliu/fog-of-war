# Clock allocation on frozen Misty Idle Budget

The user requested a comparison of conservative and aggressive dynamic timing,
and chose frozen Idle Budget as the base so timing is isolated from the newer
deeper-search composition. No board cap, search roots, tree cap, evaluator,
guard, emergency choice, or native binary changes. The control remains the
exact 19/24-versus-Adaptive and 15/24-versus-v1 Idle Budget candidate.

The opt-in `--timing-profile` scales the existing clock-derived target by 0.4,
0.8, or 1.2. It caps the three profiles at 2, 4, and 6 seconds, respectively,
and gives each a floor of half the increment (one second in normal games).
The original final clock reserve always overrides that floor near flag fall.
Both the ordinary controller and Idle Budget's continuation allowance read the
same scoped timing function. Actual wire clocks are never changed or invented.
The function is restored on success or exception; no flag delegates to the
unchanged parent entrypoint.

| Clock remaining | Conservative | Moderate | Current parent | Aggressive |
| --- | ---: | ---: | ---: | ---: |
| 3 minutes | 2.00 s | 4.00 s | 5.00 s | 6.00 s |
| 2 minutes | 1.52 s | 3.04 s | 3.80 s | 4.56 s |
| 1 minute | 1.04 s | 2.08 s | 2.60 s | 3.12 s |
| 30 seconds | 1.00 s | 1.60 s | 2.00 s | 2.40 s |
| 10 seconds | 1.00 s | 1.28 s | 1.60 s | 1.92 s |

These are total turn allowances, not required thinking durations. Retained
belief stays capped at 262,144 boards, search roots at 32, and tree nodes at
8,192. The original one-second search reserve during idle continuation remains.
Unused time cannot be turned into deeper/larger trees by this experiment.

## Registered evaluation

The [Linux V2 protocol](../benchmarks/plans/sketch5-misty-time-allocation-2026-11-04-v2.json)
pins 561 source/input files. It runs 21 independent Linux contract/parity/private
diagnostics, then eight safety games per arm (four 30+1/80-ply and four
180+2/60-ply), then 24 full 180+2 games per arm against the unchanged Idle Budget
parent. All 96 scheduled games are sequential, with balanced colors and fresh
seeds. Profile order rotates between paired blocks. Only after all eligible
screens finish may one clean candidate scoring at least 15/24 advance. Selection
ties favor conservative, then moderate, then aggressive. No automatic promotion
or confirmation follows; the full goal still requires fresh >=18/24 scores
against the frozen Linux incumbent and every other stored strong opponent.

The existing two physical CPUs/four hardware threads, CPU affinity, nice10,
8 GiB address-space ceiling, measured 6 GiB memory gates, process-local THP
setting and host-admission rules remain. No GPU or parallel timed games.
The bounded admission allowance is 30,000 seconds across the cohort; individual
waits retain the existing 900-second limit. Failure stops for review with all
evidence retained, rather than silently replacing seeds or excluding losses.

We record allowances and actual decision/belief time, tree nodes and iterations,
guard completion, idle continuation/recovery, emergencies, both clocks, all
failures, paired scores and intervals. More time permitted is not evidence of
more useful computation; a mechanism gain is not game-strength evidence.

## Completed local mechanism pilot

The [V2 local pilot](../results/macos-misty-time-allocation-2026-11-04-v2/gate.json)
passed all 21 processes: 210 budget arithmetic cases and controller restoration,
two default-off fixed-work parity pairs, and four retained-private-world
contexts compared under all four timing policies. Roots and pre-decision
snapshots match within each comparison. These are explicitly re-rooted
diagnostic contexts, not reconstructed full beliefs or full games. No referee
truth enters the bot. Mac results are not pooled with Linux strength results.

Three contexts used about 0.2–0.7 seconds under every timing profile, producing
identical trees, iteration counts and moves despite different time allowances.
The fourth used 0.902/1.452/1.852/2.252 seconds under conservative/moderate/parent/
aggressive, respectively; iterations rose from 81,216 to 208,608, but all chose
`g7f6`. This supports measuring both time actually used and what stopped the
search. It establishes no stronger profile and does not select one.

V1 failed its first local contract before native diagnostics or games: exact
floating-point equality rejected mathematically equivalent reserve expressions
at tiny clocks. The failed protocol, logs and source snapshot remain. V2 checks
that independent calculations agree within 1e-12 seconds; production policy is
unchanged, and all native diagnostic and game seed ranges are fresh. None of
the original failed protocol's games are rerun.

The predecessor finished at 13.5/24 early-only, 10.5/24 shield and 10.5/24 captor,
with no advancement. Its independent terminal audit passed all 96 attempts and
7,710 decisions and verified the worker absent. The timing sources were then
uploaded and verified, with no running or duplicate job before dispatch.
`sketch5-misty-time-allocation-v2` launched on Sketch5 at approximately
08:25 UTC, PID 1805844, using the managed compute lock. Its 21 Linux diagnostics
and 24 safety games gate the 72 strength games; launch alone establishes no
passed gate or stronger bot. The separate deeper-search preflight remains
registered and unlaunched. Neither feature is combined with the other here.

## Linux diagnostic audit and initial safety progress

At 08:35 UTC, the worker remained live. All 21 Linux diagnostic processes passed.
An independent local, read-only review of those Linux records also passed,
checking 715 pinned inputs including the cohort's 561 source/input hashes,
commands, CPU affinity, host admission, resource measurements, private snapshots,
default-off parity and timing arithmetic. It started no bots or games. Evidence:
[independent diagnostic audit](../results/macos-misty-time-diagnostic-review-2026-11-04-v1/audit.json).

Three retained-private contexts again produced identical moves, nodes and
iterations across all timing policies. In the fourth, actual decision time was
0.903/1.455/1.853/2.254 seconds for conservative/moderate/parent/aggressive.
Iterations were 31,040/41,312/64,288/54,208 respectively, so a larger allowance
did not monotonically increase work in these separate wall-clock executions.
All chose the same move. This is diagnostic evidence only, not a profile ranking.

The initial short-clock safety games are partial: conservative 0/2 and moderate
0.5/1, with aggressive not yet started and zero reported failures. Conservative
had 17 emergency decisions across its two games. These are 30+1 games capped at
80 plies; their scores do not enter the normal-clock strength comparison. All
24 safety games must pass before the 72 strength games begin. The running
cohort and its registered selection rules remain unchanged.

## First five closed safety games: allocation mechanism

A separate read-only review passed all five fetched closed games and 353
private-wire decisions, with 637 pinned inputs. It rechecked source identity,
commands, clock arithmetic, resources, host admission and the recorded decision
audits before describing the traces. Evidence:
[mechanism review](../results/macos-misty-time-mechanism-review-2026-11-04-v1/audit.json).
The unequal, partial sample is not a profile-strength comparison.

Conservative's two 30+1 games had 17 unfinished-empty decisions among 57 moves;
all 17 used the emergency selector. None was a completed-empty belief. All 17
had the same scheduling obstacle: the extension's deadline is
`turn_start + allowance - min(0.15, 0.10 * allowance) - 1.0`.
Their allowances were below one second, so this deadline had already passed
before the turn began. The ordinary 30%-of-allowance belief phase still ran,
but no extra continuation slice could run. This follows from the source and is
confirmed by the trace; it does not establish that another slice would recover.

For example, 2121101 Black's last move, ply 79, had 52.07 seconds on the clock
and a 0.657-second turn allowance. It spent 0.197 seconds on the unfinished
belief update, returned the emergency `f7e6`, and lost with the king capturable.
The earlier empty decisions were intermittent, not one permanent completed-empty
episode. White's last `a5a6` was also an unfinished-empty emergency. Neither loss
is a timeout or proof that a particular alternative action wins.

The two moderate games and first aggressive game all reached the 80-ply cap,
with no emergency decisions. Their histories differ, so they are not matched
counterfactuals for conservative's losses. No profile is selected from these
five safety games. The normal-clock conservative profile can also have no extra
continuation window when its allowance is about 1.11 seconds or less; therefore
this interaction should be tracked separately by time control and clock.

A bounded follow-up, **not implemented or mixed into this cohort**, would test
whether scaling the emergency search reserve with the total allowance restores
useful continuation at low budgets. It would keep the total deadline, native
belief, root cap and evaluator fixed. It needs private-history mechanism and
clock-safety checks plus fresh strength seeds. More continuation might still
find no compatible boards, or leave too little search time after recovery.

## Short-clock stage complete, 08:57 UTC

All 12 short-clock safety games completed with zero technical failures. A closing
[read-only audit](../results/macos-misty-time-short-safety-review-2026-11-04-v1/audit.json)
passed all 806 private-wire decisions and 735 pinned inputs. Conservative scored
1/4 (1W/3L), moderate 2.5/4 (1W/3D), and aggressive 2/4 (1W/2D/1L).
These capped safety scores are excluded from strength selection.

Conservative had 26 unfinished-empty emergencies across 118 moves; every one
had an impossible extra-continuation deadline already at turn start. Moderate
and aggressive had none in their respective four games. The parent also had
13 unfinished-empty emergencies across these games. Its turn-start continuation
window was positive, but no extra slice ran; a positive initial window does not
guarantee time remains after the ordinary belief phase. No belief extension
activated on either side in this short-clock stage.

Sketch5 PID 1805844 remained live at 08:57:03 UTC. Its first conservative
180+2/60-ply safety game drew at the move cap with zero candidate emergencies
and a clean audit; the opposite-color game was next. The normal-clock safety
stage and all 72 strength games remain incomplete. No candidate is selected.

## Timing-aware future opponent validation

The older five-opponent auditor assumes the original five-second policy for
every bounded Misty bot. Reusing it unchanged would incorrectly reject a valid
timing descendant. A separate
[timing-aware audit](../benchmarks/misty_timing_validation/audit.py) now reads the
explicit timing-only flag identity and independently checks the actual clock
formula for that profile. It does not replace or normalize saved telemetry.
Untimed opponents retain the original checks. Native Adaptive and auxiliary
interfaces remain distinct; all original source files are unchanged.

The [replay harness](../benchmarks/plans/macos-misty-timing-validation-harness-2026-11-04-v1.json)
passed 13 sequential local processes, 778 saved decisions and 144 malformed
cases with 706 pinned inputs. Saved games cover both colors against the two
native interfaces and earlier Misty, plus both colors of every timing profile.
It rejects mismatched/undeclared profiles, altered clock or budget metadata,
missing private decisions, stale endpoints, invalid memory measurements and
wrong adapters. The existing five-opponent command/schedule/result contracts
also passed, including rejection of incomplete cohorts and 17.5/24 scores.

[Gate evidence](../results/macos-misty-timing-validation-harness-2026-11-04-v1/gate.json)
is harness validation only: no new games, selected candidate, bound validation
protocol or dispatch authorization. A selected timing candidate still needs a
fresh unchanged 24-game comparison with each of the five stored strong
opponents, and Linux runtime/artifact revalidation. Deeper/32K-search variants
are deliberately outside this timing-only audit.

## First five normal-clock safety games

The next [closed-prefix audit](../results/macos-misty-time-normal-prefix-review-2026-11-04-v1/audit.json)
passed all 17 fetched games (12 short, five normal), 1,106 decisions and 805
pinned inputs. The first five 180+2 games drew at the 60-ply safety cap. Neither
side had an emergency, an unfinished-empty initial belief update, or an extra
idle continuation. This prefix does not test late-game exhaustion or establish
a profile's strength.

| Candidate profile | Games / decisions | Mean allowance | Mean actual time | Median actual time | Incomplete optional checks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Conservative | 2 / 60 | 2.00 s | 1.68 s | 1.98 s | 31/60 |
| Moderate | 2 / 60 | 3.81 s | 2.56 s | 3.49 s | 20/60 |
| Aggressive | 1 / 30 | 5.63 s | 3.45 s | 3.76 s | 4/30 |

The moves differ between profiles; these are descriptive runtime summaries,
not matched-position effects. Mandatory king-risk checks passed for searched
decisions. Optional checks retain their existing cancellation contract, so
their incompletion is not a technical failure. The larger allowance is not
always consumed, and neither duration nor optional-check completion establishes
a better move. All registered remaining games continue unchanged.

## Five-opponent runner prepared, November 4 09:28 UTC

The separate [validation runner](../benchmarks/misty_timing_validation/study.py)
now uses the timing-aware audit and exact frozen opponent commands. It requires
all 96 source games and all 21 diagnostics to finish cleanly, recomputes the
registered selection across all three screens, and requires an independently
reviewed terminal record before any validation games. One unchanged timing
profile would then play 20 capped safety games and 120 fresh strength games:
24 against each of Adaptive, auxiliary recovery, opening-only Misty, resolving
Misty and Idle Budget. All five need at least 18 points; no pooled score,
automatic confirmation or promotion is allowed.

The [local runner harness](../results/macos-misty-timing-validation-runner-2026-11-04-v2/gate.json)
passed 13 processes, 778 authentic saved decisions, 19 invalid selection or
configuration cases, and 36 deliberately damaged replay copies. Every damaged
copy retained its replay, summary and failed audit. Synthetic selection outcomes
and schedule entries are test fixtures, not real results or reserved game seeds.
The run held the local compute lock with a 6 GiB monitor; peak measured RSS was
about 34 MiB. No bot process or new game ran.

V1's system-Python launcher failed importing `chess` before acquiring a lock or
starting child tests. Its failed launch is preserved. V2 uses the already pinned
Mac Python interpreter with unchanged code and cases. These are harness checks,
not a Linux execution check or evidence of bot strength.

No validation candidate, seed allocation or executable study protocol is bound
yet. The current timing worker still owns Sketch5's source/compute locks, and
none of these new runner files has been uploaded. A qualifying completed screen,
independent terminal audit, Linux artifact checks and a fresh registered protocol
remain prerequisites. The latest remote snapshot reports 20/24 safety games
complete with zero technical failures; all 72 strength games are pending.

The [terminal review entry point](../benchmarks/misty_time_allocation/terminal_review.py)
is now prepared. Before producing selection evidence it requires a fresh remote
snapshot proving that the correct worker finished successfully and is absent,
the complete current 96-game ledger, all 21 diagnostics, private-wire and clock
audits, source identity, raw host-admission checks and independent recomputation
of the registered selection. It also compares each summary's game accounting
with the individually audited record.

Its [locked contract check](../results/macos-misty-timing-terminal-contracts-2026-11-04-v1/audit.json)
passed with 716 pinned inputs: a genuinely completed predecessor was accepted,
the current live worker was rejected, and eight corrupt termination records
were rejected. This checks termination contracts only; the timing cohort has
not received a terminal audit. At 09:34:53 UTC, the same worker remained live
with 22/24 safety games complete and zero technical failures. The final two
normal-clock conservative games remained; no strength games had completed.

## Safety complete; first strength loss inspected

All 24 safety games passed their worker audits. The independent
[complete safety review](../results/macos-misty-time-safety-complete-review-2026-11-04-v1/audit.json)
passed 1,526 decisions and 906 pinned inputs, including all 561 cohort source
pins. All 12 normal-clock games drew at the 60-ply cap; there were no emergency
moves or idle-recovery activations on either side. Short-clock results and their
26 conservative emergencies remain unchanged. Capped scores do not enter
selection.

| Normal-clock profile | Candidate decisions | Mean actual time | Median actual time | Final clock range |
| --- | ---: | ---: | ---: | ---: |
| Conservative | 120 | 1.63 s | 1.97 s | 187–197 s |
| Moderate | 120 | 2.73 s | 3.53 s | 152–163 s |
| Aggressive | 120 | 3.42 s | 4.01 s | 118–158 s |

The different histories prevent causal move-quality comparisons. Conservative
banked time on average, while the other profiles spent some of the initial
reserve. Optional late checks remained incomplete on 59, 43 and 19 decisions
respectively, with mandatory king scans passing. These opening-length games do
not establish late-game safety or general strength. The original worker advanced
to the registered 72-game screen without a new launch or source change.

The first full game, conservative Black 2123101, lost by king capturability at
38 plies. A [25-game closed-prefix audit](../results/macos-misty-time-first-strength-review-2026-11-04-v1/audit.json)
passed all 1,564 decisions with 921 pins. The first strength score is **0/1**;
the other profiles had no completed strength games at this snapshot. There were
no forfeits, clock or provenance failures.

At ply 33, Black searched 71 current worlds from an unfinished, truncated belief
and selected `g4e3`. At plies 35 and 37 it had zero current worlds while enumeration
was still unfinished. It began those turns with 182.06 and 183.21 seconds on its
clock. Each two-second allowance gave the ordinary belief phase about 0.60 s and
another 0.25 s of continuation (50 slices), reaching the fixed recovery deadline
at about 0.85 s from turn start. Neither continuation recovered a board; there
was no search, and the reserved search time went unused.

Black's delivered private observation showed a White rook on d8 at ply 35 and
on e8 at ply 37, with its own king on g8. Its inherited lexicographic emergency
selector nevertheless chose `a7a5`, then `a5a4`. This is the previously documented
visible-threat weakness, now occurring under the conservative timing profile.
It is distinct from the short-clock case where extra continuation could not run
at all. It is also an unfinished empty output, not a proof that every compatible
state has been eliminated. No alternative continuation was simulated, and no
claim is made that longer thinking or a different fallback would win this game.
The existing emergency-policy studies and their negative results remain relevant;
we do not start a duplicate repair or change this cohort based on this one loss.

Replay: [2123101 Black](../results/sketch5-misty-time-allocation-2026-11-04-v2/matches/screen-conservative-2123101-black/game/2123101-black.json).
The decision account above uses Black's delivered private observations and
recorded own actions; full-board information was not supplied to the bot.

## First completed strength pair: two different loss mechanisms

Conservative's first balanced pair finished **0/2**, with no technical failures.
The [sealed pair review](../results/macos-misty-time-first-pair-review-2026-11-04-v1/audit.json)
passed a 26-game/1,653-decision prefix audit and then examined all 127 decisions
and 3,365 logged root visits from both players in the pair. It ran two read-only
processes under the local lock with 937 pinned inputs. Private-root calculations
were saved and hashed before referee-board labels were added. No engine calls,
new worlds, alternative policies or continuation games were used.

The Black loss above followed unfinished-empty belief output and two emergency
moves. The White loss had **no emergency decisions**. Its significant material
losses occurred while the current belief enumeration was complete and reported
untruncated:

| White decision (zero-based ply) | Current worlds / logged roots | Private-root evidence | Recorded behavior and subsequent reply |
| --- | ---: | --- | --- |
| 68: `Qe2xe8` takes a visible rook | 2,201 / 32 | A recapture was available in 29/32 roots; the actual `Nf6xe8` reply was represented. | Optional material check expired after 1.214 s; the proposed move survived. The knight captured the queen. |
| 70: `Re1xe8` takes that now-visible knight | 4 / 4 | All four roots allowed a recapture. Postgame audit found the actual piece placement among them. | Completed material check changed `Re1e2` to `Re1e8`; `Bc6xe8` then captured the rook. |
| 88: `b5b6` | 26,919 / 32 | The separate mandatory king scan counted danger in 116/1,000 sampled worlds and found no zero-estimated-risk alternative. | Both optional checks completed; the game ended by king capturability. |

At ply 68 the bot had 189.06 seconds on its clock but a two-second turn allowance;
the whole decision used 1.980 s. Its chosen-move value was +0.161 and its mandatory
king-risk estimate was zero. The knight and bishop that could recapture were
hidden in the delivered observation. Nevertheless, recapture was already
represented in the sampled private belief. Missing the exact actual board from
the 32 roots does not explain away this threat. At ply 70, the four-root sample
covered the entire current four-world belief and the optional guard completed,
so that exchange also cannot be explained solely by missed support or expiry.
A rook-for-knight exchange loses less than the material guard's default
three-pawn threshold; recapturability alone does not establish an erroneous move.

These counts describe available replies on logged sampled boards, not posterior
probabilities, opponent intent or forced outcomes. A completed current belief is
not a claim to retain every historically compatible board. The terminal move
does not establish that the position was savable, and none of this analysis proves
that more time or another policy would win. Both losses and all decisions remain
in the evidence; the cohort and its selection rules are unchanged.

Replay: [2123101 White](../results/sketch5-misty-time-allocation-2026-11-04-v2/matches/screen-conservative-2123101-white/game/2123101-white.json).
Private record SHA-256: `ed17dc290a3508b6d91b621daeb00868173ac3403bd8394f7824f8b6c3d4dd35`.
Postgame labels SHA-256: `e889f6a3b1616073722613d5086ca4a7b12d48526f0c2670c2c4383a1c145fda`.

### Source-backed follow-up idea, not a tested change

The frozen `_commit_material_check` calls `_risk(m)[0]` for each value-band
candidate in its preliminary king-ranking pass. `_risk` computes both king risk
and the expensive static-exchange material test even though that pass uses only
the king component. Its implementation hash is
`d1fc263384ea996d0290ae8ec610562439c0a6eb817a812bf60bdbe3d75068b7`, identical
in the inspected Mac source and the frozen Linux installation manifest.

A bounded future optimization could separate king-only work from material work,
keeping the same sampled worlds, thresholds and final decisions when all checks
complete. It could defer exchange analysis until the material veto actually
needs it. That may reduce optional-check expiry; it has not been implemented or
measured and is not a claimed repair for these games. Any test needs a separate
registered protocol, completed-run semantic parity, deadline fixtures and fresh
held-out validation. It must not alter the active timing cohort or silently
replace the already queued deeper-search study.

Follow-up: the independent [material-guard scheduling diagnostic and integration](misty-material-guard-scheduling-2026-11-04.md)
subsequently passed locally. The opt-in patch preserves completed decisions in
the tested contexts and reduces otherwise unused SEE work. The two development
captures above remained unchanged in the fixed-root comparison. No full games
or server upload followed, and this timing cohort still uses its original guard.

Subsequently, the independent optimization entered a preregistered Mac-only
24-game screen. Its first 12 games scored 6.5 points, with zero candidate
emergency decisions and clean audits. That partial result is recorded in the
material-guard report above. The Linux timing cohort remains unchanged: frozen
Idle Budget parent, original guard, and conservative/moderate/aggressive timing
profiles only. No results are pooled between hosts or features.

## Partial normal-clock evidence: continuation helps sometimes, but can stall

A read-only review of the first 27 completed strength games records conservative
3.5/8, moderate 6/10 and aggressive 5.5/9. The existing worker audits are clean;
this review reads those audits rather than independently rerunning them. All
three 24-game screens remain incomplete and unchanged.

Across their different game histories, mean actual decision times were 1.66,
2.69 and 3.00 seconds respectively. The aggressive arm's average allowance was
5.29 seconds. These are descriptive averages, not matched-position evidence
that a particular time budget produces better moves.

The aggressive arm recorded five successful extra belief continuations across
two wins: White 2123301 at plies 44/46 and Black 2123303 at plies 21/23/27. They
started with zero current worlds, spent another 0.115–1.959 seconds enumerating,
then searched 1–60 recovered current worlds. Mandatory king scans completed.
Every successful continuation in the fixed prefix is included; the selection
does not filter by game result. These are five turns in two games, not five
independent wins, and we have not shown either win depended on the timing change.

In contrast, aggressive Black 2123305 lost after 44 plies. At ply 33 it searched
45 current worlds, with 139,285 older inputs still pending. Its visible enemy
rook on e1 was represented in all 32 logged roots; none represented the second
rook on d1 that later recaptured. That second location is postgame information,
not an input to the bot. Sampling 32 of 45 worlds does not prove the recapture
was absent from the whole current belief or explain the subsequent failure.

At each of plies 35–43 it returned an emergency move with zero current worlds
and unfinished enumeration. Across those five turns it spent 18.868 seconds on
belief work and processed 71.37 million additional native transitions; 24,823–
261,820 older inputs remained pending at the observed endpoints. It still had
131.59 seconds on the clock before its final move. This was unfinished empty
output, not proven exhaustive contradiction or a clock forfeit. The delivered
private observations showed a white knight on e5 at ply 37 and c6 at ply 39;
the inherited emergency selector continued its pawn advance/capture sequence.
No alternative move or continuation has been simulated, so savability is unknown.

Both outcomes matter for the next decision: extra continuation can restore a
searchable belief, but more time does not guarantee it. Preserve this timing
comparison and the queued search-stop diagnostic. Do not revive the failed
larger-belief or event-fusion changes, or combine features, based on this partial
prefix. A future retention change would first need evidence about where useful
support is lost or delayed.

[27-game record and input hashes](../results/misty-time-partial-review-2026-11-04/prefix-27-games.json).
[All successful continuation records](../results/misty-time-partial-review-2026-11-04/successful-continuations.json).
