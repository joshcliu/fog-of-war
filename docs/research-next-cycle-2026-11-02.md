# Confirmation and the next research cycle — November 2, 2026

The user authorized 100 fresh games of the exact 18.5/24 all-game resolving
candidate, followed by evidence-driven feature combinations. Extra compute is
authorized, but the confirmation preserves the original candidate's runtime,
flags, resources and 180+2 clock. Timed parallel calibration previously failed;
extra CPUs do not authorize pooling differently resourced match results.

The THP confirmation subsequently stopped before game 12 when host admission
expired, with 9 wins and 2 losses and no failed game. The user explicitly approved
retaining those 11 results and completing only the original 89 unattempted games.
The [approved amendment](misty-confirmation-admission-amendment-2026-11-02.md)
preserves every bot and eligibility setting, carries forward the cumulative wait
budget, and distinguishes a pre-game availability suspension from a failed game.
Its continuation was dispatched at 21:49 UTC after the diagnostic terminated.
Remote preflight passed; host readiness still gates game 12. Original results
remain immutable.


Update: the subsequent paired process-local huge-page diagnostic passed (default
4/8 startup failures versus 0/8 with THP disabled, median 10.107s versus 0.390s).
The new `sketch5-misty-resolve-confirmation-thp-v1` pipeline runs eight fresh
safety games then 100 fresh games, with the memory policy applied symmetrically
to both unchanged bots. Seeds are 1591101–1591104 and 1592101–1592150. This is a
separate registered environment repair; the original failed attempt remains.
See [startup repair](incumbent-startup-repair-2026-11-02.md). Future feature arms
must all use the same validated environment, with a fresh parent control.

## Original confirmation — stopped at first startup

- Protocol: `benchmarks/plans/sketch5-misty-resolve-confirmation-2026-11-02-v1.json`.
- Job: `sketch5-misty-resolve-confirmation-v1`.
- Runner: `benchmarks/run_misty_resolve_confirmation.py`.
- Output: `results/sketch5-misty-resolve-confirmation-2026-11-02-v1`.
- Fifty fresh paired seeds, 1562101–1562150; 50 games per color.
- Existing System-allocator native module, 32 roots, 8,192-node ceiling,
  262,144-world belief cap, five-second adaptive maximum, resolving throughout.
- No new feature, binary rebuild, king-priority change or evaluator change.
- Reuse the exact candidate's completed eight safety games and 24-game screen;
  verify hashes and identity before proceeding. New result-accounting regression
  checks run under the remote compute lock.
- Confirmation passes only after all 100 games: at least 60 points, paired 95%
  interval lower bound above 50%, zero forfeits on either side, clean audits.
  This does not itself promote a default or pick a best 24-game window.
- Preserve every startup/game attempt and stop for review on an infrastructure,
  clock, provenance or resource error. No unscored bot warmups or retries.

The first attempt failed before any move: the frozen incumbent reached its native
Stockfish initialization deadline after 10.03 seconds. All provenance, accounting
and host-readiness checks had passed. One incumbent forfeit is retained; zero
games were played. A separate bounded startup trace is registered; no confirmation
retry or seed substitution is authorized by this report.

The original 24 games averaged 161.6 seconds/game: about 4.5 hours of game time
for 100. Three 20-second host-readiness samples before each game add at least
1.7 hours. Rough expectation is six to eight hours under similar conditions;
load waits or a failure can change this. Readiness checks cannot guarantee
startup reliability, as the prior soft-selection cohort demonstrated.

## Proposed feature experiment: separate useful search from tree growth

The four-arm diagnostic V2 completed 380 private decisions but failed its
emergency-count gate: S and RS each had one extra emergency at the same historical
turn. No strength games advance from this cohort. The evidence and the separate
[knowledge-distance source-review lead](misty-kluss-semantics-2026-11-02.md) are
preserved for the next bounded design; confirmation remains unchanged.
See the [factorial protocol and implementation](misty-search-factorial-2026-11-02.md).
No game cohort is registered or launched for these combinations. Freeze B as
the 18.5/24 parent, not whichever later candidate happens to win a small batch.
Evaluate these four arms in a bounded factorial study:

| Arm | Tree-cap refinement | Soft neighborhood selection |
| --- | --- | --- |
| B | Off | Off |
| B+R | On | Off |
| B+S | Off | On |
| B+R+S | On | On |

Evidence: 359 of 843 searched decisions in the parent finished with at least
half a second left and a large tree. Separate diagnostics reproduced both a
capacity stop and a leaf-selection stall. Refinement continued solving from
224 to 1,024 iterations without growing the tree. Soft selection expanded an
opening tree from 129 to 7,938 nodes. Neither establishes better play.

R should improve the strategy on an already constructed tree. S should find
additional expandable leaves. They may complement each other, or S may consume
the budget R would otherwise use. Extra iterations could also reinforce an
inaccurate leaf value. This is why the individual arms matter.

The existing soft-selection entry point requires refinement. A new soft-only
wrapper now separates S, with remote default-off and production-command checks
pending. Do not label the previous combined adapter as S alone. Keep roots, belief limits,
evaluator, time controller and native module fixed wherever the intervention
permits. Record every necessary implementation difference.

Before games, freeze unused private-history streams and test expansion progress,
iterations per completed policy, retained work on cancellation, legality, current
belief endpoints, evaluator calls and elapsed time. The optional king guard may
cancel atomically; requiring every optional audit to finish would change the
existing contract. No referee truth enters a policy decision.

If those gates pass, register eight safety games for each new arm, then 24
normal-clock games per eligible arm, including a fresh B control. Interleave
arms by seed pair with a predetermined rotated order; games remain sequential.
Use shared fresh seed blocks to reduce scheduling/order effects, recognizing
that different policies cause different game trajectories. Do not mix these
games into the current 100-game confirmation.

Complete all eligible screens before selecting at most one successor. Report
both performance against the frozen incumbent and comparison with B, including
uncertainty; do not infer an interaction merely from four noisy point estimates.
Require the existing clean-screen advancement rule. A 20/24 result is a milestone,
and any selected successor still needs its own untouched 100-game confirmation.
No specific seed range or executable cohort is reserved by this design.

## Subsequent ideas, ordered by current evidence

1. **Coverage-aware roots at a fixed budget.** Test king/threat diversity within
   32 roots before blindly increasing the count to 256 or 4,096. Use appropriate
   sampling weights and a uniform support component. Verify private-history
   consistency and whether rare threats are represented in the actual search.
   Earlier native Obscuro results make wider search an uncertain hypothesis,
   not a demonstrated improvement transferable to Misty.
2. **Opening and repetition robustness.** All five parent losses were White;
   one early queen attack was represented in all eight compatible worlds, and
   another game drew by repetition despite a high value estimate. Inspect the
   earlier decisions, not only terminal moves. Test an observation-conditioned
   opening policy or repetition-aware evaluation only after reproducing the
   failure mechanism on held-out histories. Do not install a forced trap based
   on the color split or one replay.
3. **Opponent-weighted proposals.** Prediction improved in older experiments,
   but root coverage and strength did not reliably follow. Require a new test
   of how weighting changes decisions on the same support before games.
4. **Recovery only when it becomes a measured bottleneck.** B used two temporary
   emergencies across 845 decisions; all five losses ended on searched moves.
   The auxiliary recovery result is useful prior evidence, but bolting it onto
   B currently targets a relatively rare event and can introduce inconsistent
   histories or additional time costs.

Heavy diagnostics or builds must wait for the confirmation compute lock. While
it runs, use saved replays, code inspection and local design work. More fixed-work
diagnostic lanes can be used under the previously validated restrictions once
the lock is available. No parallel timed matches without a new passing calibration.

## Active goal prompt

Develop a reproducibly stronger Fog of War bot in this repository. Reach at
least 20/24 points in a fresh, preregistered, balanced-color screen against the
frozen Linux incumbent, then validate the unchanged candidate on 100 fresh games
with at least 60 points and a paired 95% interval lower bound above 50%. Require
independent replication and checks against other opponents before proposing a
default change. Do not declare success from a selected lucky batch.

Start by finishing the exact 18.5/24 Misty candidate's confirmation. Use the
experiment history, source, papers and player-private replays to identify
concrete bottlenecks. Form bounded hypotheses, implement them cleanly, test the
mechanism and safety, then measure playing strength. Compare individual changes
and justified combinations with their frozen parent. Prefer experiments that
distinguish explanations; change direction when evidence contradicts an idea.

Work autonomously within AGENTS.md and the authorized Sketch5 resources. Preserve
frozen artifacts, complete registered cohorts, count every failure, keep unseen
validation seeds, and never feed referee truth into decisions. Keep confirmation
separate from tuning. Maintain reproducible protocols, hashes, results and brief
updates explaining what changed in our understanding and what comes next. Use
additional compute only where calibration supports a fair comparison. Request
input for unavailable access or scope changes; do not silently retry failed
cohorts, relax gates, upload to the arena or publish externally.

The user activated this goal on November 2. Both separate automations remain
paused; the active goal does not resume them. The structure follows the official
[Goals guidance](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex):
an outcome, auditable evidence, constraints, iteration policy and stop conditions.
