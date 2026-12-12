# Guard attribution and two bounded cost diagnostics

These are development diagnostics. They do not change the deployed bot, the
frozen benchmark, or the running Linux arena-terminal comparison. The goal of
fresh >=18/24 against Linux Adaptive and the other stored opponents remains
unmet by these measurements.

## All completed combined-repair screen games

The registered read-only audit examined all 18 completed games from the stopped
combined-correctness screen, both players, with no outcome filtering. Their
original 12/18 score and six unplayed games are unchanged. It verified saved
actions against replay plies, both private observations against the referee,
completed game audits and pinned inputs. No search or new game ran.

| Measurement | Combined candidate | Idle Budget parent |
| --- | ---: | ---: |
| Decisions | 917 | 920 |
| Emergency decisions | 0 | 8 |
| Incomplete defensive checks | 215 | 180 |
| Incomplete material checks | 87 | 51 |
| Final king-guard changes | 12 | 11 |
| Final guard returned an earlier redirected input | 3 | 4 |

The final guard can undo an earlier guard's choice, but that alone does not
establish a bug. In candidate game 2406109 White, ply 36, the material prune
changed Kg2 to Qxf8. The sole current world marked Qxf8 as immediate king loss
and Kg2 safe. The final guard correctly restored Kg2, although a visible rook
then captured the queen. Reordering the guards blindly would remove that rescue.

All six candidate losses ended with search decisions and complete independent
king scans. None had a zero-risk action in the recorded sample. Five final
positions had retained or unfinished beliefs; the other had four exact worlds.
This is not proof of forced loss in the actual position, or of optimal earlier
play. It does rule out an absent last-turn king scan or fallback as a universal
explanation for these particular losses.

Eight candidate queen/rook captures involved an attack knowable before the
decision. Most were exchanges or accompanied by larger captures; raw capture
counts are not a blunder count. The arena Foggy Fischer Rxa5 example has no
equivalent internal telemetry, so this audit cannot attribute its original choice.

Protocol: `benchmarks/plans/macos-combined-guard-attribution-2026-11-05-v1.json`.
Evidence: `results/macos-combined-guard-attribution-2026-11-05-v1/audit.json`.

## Completed SEE cache: failed usefulness gate

The first new hypothesis reused only completed static-exchange values within a
turn, keyed by complete piece/turn/EP/castling metadata and target square, with
an 8,192-entry limit. It checked the existing deadline even on cache hits, reset
between turns, and never cached exceptions. No launcher imported it.

The diagnostic selected the first eligible decision at/after ply 20 in each of
the 18 screen games. Completed two-guard choices, stage outputs, samples and RNG
matched under ABBA ordering. Scope, cache-hit cancellation and 16 guard
interruption checks passed. However, exchange evaluations fell only 6.4%, total
guard time was 1.028 times baseline, and none of 108 deadline pairs gained a
completion. The usefulness gate failed. Preserve it; no integration or games.
The cache never reached its capacity in these cases, so the negative result is
not evidence that a larger cache would solve it.

Protocol: `benchmarks/plans/macos-see-memo-diagnostic-2026-11-05-v1.json`.
Evidence: `results/macos-see-memo-diagnostic-2026-11-05-v1/gate.json`.

## Catastrophe short-circuit: small-input mechanism gate passed

The second hypothesis avoids unnecessary alternatives rather than caching them.
The existing catastrophe guard checks material risk for every candidate before
determining whether to keep the input. A separate callable now returns early
only when the input is below the existing material threshold and at or below
the existing king-risk floor. Under those conditions neither original redirect
stage would change the move. All other branches retain their original policy.
The installed engine and all defaults remain unchanged.

Selection was the first eligible decision at/after ply 40 from all 18 streams.
One ended before eligibility and was skipped without replacement. All 17
completed ABBA comparisons matched moves, RNG and sampled worlds. Tests also
compared the adaptive and flat configurations with deterministic nonuniform
mixed inputs, and checked 16 injected guard cancellations: 67 contracts total.

Aggregate median guard duration was **4.48%** of baseline, and material calls
were **2.73%** of baseline. Across 102 deadline pairs at 5/20/100 ms, with both
arm orders, the candidate completed **50 additional checks**, with no reverse
cases. These are Mac timings on recorded subsets of at most 32 worlds, not the
original up-to-1,000-world guard samples or a Linux playing-strength result.

Every primary timing case retained its input move. This is favorable evidence
for avoiding unnecessary work, but does not adequately exercise real redirect
decisions. Broader private pools, deliberately unsafe input actions, full-turn
default-off parity, and ordinary-history/Linux checks must precede a separate
strength protocol. The original purified mixtures were unavailable; the fixed
unit-mass and nonuniform mixtures are controlled inputs, not reconstructed
production policies. The failed cache is not included in this candidate.

Protocol: `benchmarks/plans/macos-catastrophe-shortcircuit-2026-11-05-v1.json`.
Evidence: `results/macos-catastrophe-shortcircuit-2026-11-05-v1/gate.json`.

## November 6: broader parity and controller integration pass

The unchanged shortcut passed all 54 adaptive/flat comparisons across eleven
historical private-support sources and eight synthetic color-reflected tactical
fixtures. Four sources contained 1,000 worlds. Twenty-four comparisons actually
redirected the input, including twelve synthetic comparisons; moves, sampled
worlds and post-call random states matched the completed parent exactly. This
closes the earlier safe-input-only gap, but uses controlled policies and action
values rather than original timed production invocations.

An instance-local opt-in controller then passed fifteen separate processes:
default-off delegation, enabled argument routing, two three-arm fixed-work
comparisons, and eight timed turns across four private contexts. Class methods
remain unchanged; only an explicitly enabled engine receives the override.
All decisions retained the existing endpoint, legality, normalized policy,
mandatory king scan, evaluator and time-limit contracts. In one paired context
the catastrophe guard used 309 ms in the parent and 14 ms with the shortcut;
this single example is not a game-strength or typical speedup estimate.

These controller checks use the frozen Mac Idle Budget native runtime with the
currently pinned shared adapters, including their later integrity repairs. The
guard source hash also matches the EP-repaired Linux release exactly, but that
does not validate the combined Linux controller. No Linux candidate was uploaded
or changed while the arena-terminal study owned its source lock.

Eight fresh, sequential capped Mac safety games have started using ordinary
observations and clocks, without injecting or resetting belief roots. They must
all pass the registered safety and activation gates. Their scores are descriptive,
not selection evidence; no strength games launch automatically.

Protocols:
`benchmarks/plans/macos-catastrophe-shortcircuit-broad-2026-11-06-v1.json`,
`benchmarks/plans/macos-catastrophe-shortcircuit-integration-2026-11-06-v1.json`,
`benchmarks/plans/macos-catastrophe-shortcircuit-wire-2026-11-06-v1.json`.
Results use the same basenames under `results/`.

## Ordinary-history safety completed

All eight capped Mac games completed and passed the registered clock, private
history, startup, policy, guard and resource checks. Every game exercised a
1,000-world king-risk sample and completed catastrophe checks. Seven reached
the move cap and were drawn; the candidate lost the remaining short-clock game.
The 3.5/8 descriptive score is not a strength result.

That loss included eight emergency decisions after the current endpoint became
empty while the retained enumeration was unfinished and previously truncated.
The backlog grew toward its 262,144-board capacity. There was no exception;
the shortcut does not address belief recovery. All four normal-clock capped
games had zero emergencies on either side.

Across the four normal-clock games, catastrophe checks completed on 115 of 120
candidate turns versus 114 of 120 parent turns. Total time inside that guard was
3.87 seconds versus 58.58 seconds. These are different evolving positions,
so this aggregate is descriptive, not a matched causal speedup estimate. It also
shows why lower guard cost alone cannot establish stronger play.

The Linux release adapter and runner are prepared. Their local routing tests
and eleven simulated orchestration scenarios passed, including rejection of
wrong parent flags, preflight failures, wrong feature flags, missing decision
streams, forfeits, missing game summaries and failed host admission. These
scenarios ran no real games or Linux decisions. The registered Linux study is
`benchmarks/plans/sketch5-catastrophe-shortcircuit-2026-11-06-v1.json`:
14 actual combined-controller comparisons, eight safety games, then one 24-game
screen against the same frozen EP-repaired combined parent. Both arms use the
archive's identical native binary; only the opt-in guard callable differs.
It has not been uploaded or dispatched because the arena-terminal cohort still
owns the server's source lock. No arena-terminal feature is combined with it.

## First six Linux arena-terminal pairs: a separate loss mechanism

The read-only review covered all twelve games from the first six completed
seed pairs, both colors and all outcomes. It verified all replay frames,
private observations, move/trace alignment and actual feature flags.
Candidate and parent each made 610 search decisions with zero emergencies.
The candidate had 156 incomplete catastrophe checks; the parent had 146.
Final king-risk scanning completed in every candidate loss.

All six candidate losses ended with no zero-risk action in the recorded sample.
The candidate was already down 7–24 points of material in those final positions.
This is evidence against fallback or an omitted final king scan as the common
last-turn cause in this prefix. It does not prove those positions were forced
losses or that earlier choices were good.

Six candidate major-piece captures involved a threat knowable beforehand.
Five were followed by an equal rook recapture. In game 71209101 White, ply 46,
the material guard redirected the proposed move to Rxe6; the visible f7 pawn
captured it next turn after a minor-piece capture credit. Both guards completed.
That is an allowed exchange sacrifice under the current thresholds, not an
established missed deadline or rules bug. Earlier material and information
choices remain worth investigating; blindly overriding all such exchanges
would discard legitimate trades.

Evidence: `results/macos-arena-terminal-prefix-review-2026-11-06-v1/audit.json`.
The prefix score remains 6/12. It does not select or alter the ongoing cohort.


## Linux dispatch after the closed-cohort audit

The arena-terminal parent comparison completed at10.5/24 and passed both its
independent provenance/referee audit and full24-game attribution. The separate
job `sketch5-catastrophe-shortcircuit-v1` launched on November6at01:36UTC. It
must pass14actual Linux controller comparisons and8safety games before its
24-game screen. No completed shortcut strength games are claimed at dispatch.
The failed arena-terminal feature is not combined with it. The full preceding
cohort recorded249expired candidate catastrophe checks; this motivates measuring
completion rate, but is not evidence of an improvement from the shortcut.
