# Experiment overview and v2 recommendation — November 4

**Misty Idle Budget is our leading checkpoint, not a confirmed universal winner.**
It already combines several successful engineering changes. No later variant
has earned inclusion based on its completed strength screen. The frozen research
incumbents remain unchanged and both automations remain paused. The research
goal is active, including the existing five-opponent validation requirement.
The user-requested v2 release candidate remains separate from experimental fixes.

## Main strength results

Scores are points, with a draw worth one half. Rows use different parents,
platforms and seeds; they are not one common leaderboard.

| Family / candidate | Comparison and result | Decision |
| --- | --- | --- |
| Original Mac search breadth | 64 roots 9.5/24; 128 roots 15/24 vs Mac Adaptive | 128-root follow-up stopped by user at 23.5/60; not promoted |
| Original Mac threat search / learned leaf | 14/24 and 10/24 vs Mac Adaptive | Neither advanced |
| Linux coverage / half leaf value / combination | 12/24, 9/24, 11.5/24 vs Linux Adaptive | All failed |
| Reliability repair / incremental recovery / capture history | 7.5/24, 13/24, 12.5/24 vs Linux Adaptive | Correctness or mechanism gains did not establish strength |
| Residual attacking policy | 9.5/24 vs Linux Adaptive | Failed; from-scratch training was separately stopped |
| 4,096 particles and clock-scaled roots | 7.5/24 vs Linux Adaptive | Broad search alone failed |
| 4,096 plus auxiliary recovery | 13.5/24; separately 58/100 vs Linux Adaptive | 100-game result inconclusive: paired interval 49–67%, below confirmation rule |
| Same family plus anytime / plus adaptive timing | 13/24 and 12/24 vs Linux Adaptive | Neither advanced |
| Exact/backlog belief preservation | 10.5/24 and 12/24 vs Linux Adaptive | Neither advanced |
| Compact partial-belief search | 10/24 vs Linux Adaptive | Failed |
| Early original-Misty three-bot cohort | Misty 13.5/24 vs Adaptive, 11/24 vs auxiliary; auxiliary 10/24 vs Adaptive | Includes all crashes/timeouts; not clean strength evidence |
| Bounded Misty with system allocator | 11/24 vs Linux Adaptive | Reliable foundation, no screen advancement alone |
| All-game resolving Misty, “v1” | 18.5/24 vs Linux Adaptive; user-shortened follow-up 16/20 | Strong incumbent result, but confirmation was stopped |
| v1 cross-opponents | 10.5/20 vs auxiliary; 12/20 vs earlier Misty | Failed its provisional 12/20-against-both rule |
| **Misty Idle Budget** | **19/24 vs Linux Adaptive; 15/24 vs v1** | Best current checkpoint; parent interval includes 50%, no independent confirmation |
| Earlier royal-priority variant | 14.5/24 vs Linux Adaptive | Failed advancement |
| Early guard / king shield / hidden captor on Idle Budget | 13.5/24, 10.5/24, 10.5/24 vs Linux Idle Budget | All failed |
| Dynamic timing, 2 / 4 / 6 second ceilings | 9.5/24, 13.5/24, 13/24 vs Linux Idle Budget | All clean; retain current 5-second policy |
| Lazy material checks | 11.5/24 vs Mac Idle Budget | Failed |
| Larger/deeper search with early guard | 14.5/24 vs Mac early-guard control | Failed; not evidence against the unmodified parent |
| Counterfactual-reach plus private-castling correction | 11.5/24 vs Mac Idle Budget | Correctness checks passed, strength screen failed |

The early 280-game heuristic study beat weak baselines and established basic
private-observation play; it is not evidence against the stronger bots above.
Stopped infrastructure attempts and all failures remain recorded separately.

## Ideas with diagnostics but no established strength gain

- **Recovery and memory:** checkpoint replay, depth-first replay, persistent work,
  capture facts, location memory and fallback-knowledge variants did not pass all
  recovery/usefulness/safety gates. The empty-state problem remains unsolved.
- **Sampling and opponent models:** dangerous-state weighting, balanced roots and
  action-disagreement sampling did not establish useful stronger play. A fixed
  prior improved observation prediction by about 16% but failed coverage. A later
  shadow likelihood pilot passed availability only. No learned evaluator or prior
  is ready to replace the tested engine.
- **More computation:** deeper refinement and larger belief storage exposed work
  allocation/availability limits. One-million-world capacity and own-event fusion
  failed their usefulness gates. More time cannot recover histories already
  discarded from a finished empty belief.
- **Solver correctness:** native opponent-reach and private-castling fixes passed
  targeted tests but their combined screen failed. A separate seed-initialization
  mismatch is now reproduced in native fixtures and two real-search regret
  resets. The user requested a fix: first-information-set seeding is now
  implemented in a separate registered two-arm study, alone and combined with
  the reach/castling corrections. Both passed Linux preflight: 21 and 4 old
  visited-state resets became zero in both repairs. V2's first safety attempt
  forfeited at startup due to CLI prefix parsing, before any move. That defect
  is patched and regression-tested; fresh V3 adds real wire startup tests.
  Neither repair has a strength score yet.
- **Engineering:** bounded work, completed-policy retention, evaluator lifecycle,
  memory allocator, coalesced scans and explicit deadlines led to the current
  stable base. Earlier failed safety versions remain failures, not evidence that
  their later corrected versions have the same defect.

The [coordinator snapshot appendix](experiment-state-appendix-2026-11-04.md)
lists tracked study records and evidence locations. Historical `running` wording
is not live process evidence: the initial November 4 remote check found no active
worker. The separate v2 release-validation jobs were launched afterward.

## What v2 RC1 includes

Use the **exact frozen Idle Budget policy**, with a relocatable release launcher:

1. Misty v1.6 with resolving throughout the game.
2. Bounded private-history belief enumeration, up to 262,144 retained worlds.
3. The tested 32-root / 8,192-node search, Stockfish leaf evaluator and existing
   king/material safeguards.
4. The current clock-scaled allowance, at most five seconds, with deadline and
   completed-policy protection.
5. Continuation of unfinished, empty belief updates using otherwise unused turn
   time, preserving the one-second search reserve.
6. Frozen system-allocator native binary and tested dependencies, bundled with
   source and notices for deployment.

This is a release of the tested combination, **not a new claim of strength over
Idle Budget**. Adding every historical feature would combine several measured
regressions and invalidate the useful evidence we already have. The user-requested
solver repairs have their own regression checks and fresh games before a final
v2 selection; they do not modify this archived checkpoint.

## Before website submission

The [new release preflight](../benchmarks/plans/sketch5-misty-v2-release-preflight-2026-11-04-v1.json)
exports a deterministic allowlisted archive, checks dependency isolation and
launch behavior, then runs two full baseline games at 180+2. All work is sequential
on Sketch5 under its source/compute locks. It preserves every failure.

That preflight completed successfully: all 12 bootstrap cases, isolated imports,
and both baseline games passed. The bot won both smoke games with zero emergency
decisions. Startup was 1.27–1.61 seconds; sampled whole-job peak RSS was below
422 MiB. These baseline wins are deployment checks, not strength evidence.
The archive is 94,412,010 bytes (90.0 MiB), with 1,089 entries and 174,824,136
expanded bytes. Its SHA-256 is
`0bf4a6bd84c666b23ce807edf4833c0897460cf9caa9547b93a251be88ec9a9d`.
The independent archive audit and two-seed source/package fixed-work parity check
also passed, with both exact decision fingerprints matching. They do not select
or tune a policy. See the [release record](misty-v2-release-2026-11-04.md).

The official starter retrieved November 4 is byte-identical to the November 2
README: Linux amd64, CPython 3.14.8, two physical cores, 4 GiB, no network,
15-second initialization and 128 MiB compressed / 512 MiB expanded ZIP limits.
The frozen engine was tested under CPython 3.14.0. Exact arena sandbox compatibility
therefore remains a separate check even if native Linux deployment tests pass.

Then run a fresh balanced-color comparison against auxiliary recovery and earlier
Misty, where v1 was less convincing, and an incumbent replication. Lock flags
before those games. Do not claim general superiority, change the research default,
or upload/activate automatically from packaging success.

Key evidence: [Idle Budget](misty-idle-budget-results-2026-11-03.md),
[v1 follow-up](submission-v1-short-evaluation-2026-11-03.md),
[4,096 family](4096-experiment-inventory-2026-10-28.md),
[timing](misty-timing-results-2026-11-04.md),
[recent solver screen](misty-private-castling-screen-results-2026-11-04.md).
