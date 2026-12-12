# Search recovery controller — November 13

**Completed and independently reviewed:** 15.5/24 points against frozen Fogitos
v5 (15 wins, one draw, eight losses), zero forfeits. This passes the screening
threshold, not confirmation. The unchanged candidate has advanced to the
separately registered [100-game confirmation](recovery-confirmation-2026-11-13.md).
The submission archive and defaults remain unchanged.

This opt-in candidate integrates the qualified streaming-witness component into
the frozen combined Fogitos controller. The submission package is unchanged.

Ordinary nonempty beliefs keep their existing root sampler. If the ordinary
queue is empty, the controller reserves at most the last750ms of Idle Budget's
extra-update allowance for exact private-suffix reconstruction. Valid current
endpoints can then supply the existing Misty search, guards and completed-policy
retention. The main queue always has priority when nonempty. The normal total
turn allowance remains capped at five seconds, with the existing search reserve.

An exact checkpoint is captured only from a complete, nonempty, never-truncated
main queue and only with at least500ms before the update deadline. Capture,
observation append and recovery costs are charged to the turn. At most eight
recovery attempts occur per game. History/continuation/call limits expire the
auxiliary task explicitly instead of raising an arena process error. No guesses,
restarts with new seeds or referee truth enter recovery.

The candidate labels its main-world count separately from searchable witness
count and records the source checkpoint, full suffix witnesses, expiry reason
and timings. Snapshot validation rejects a witness policy after an observation
or a switch back to the main belief. Witnesses are biased feasible scenarios,
not calibrated posterior samples. Nonempty-but-inadequate beliefs are outside
this experiment's hypothesis.

## Registered stages

Protocol: `benchmarks/plans/sketch5-recovery-controller-2026-11-13-v1.json`.
Runner: `benchmarks/suffix_witness/controller_study.py`.
Remote job: `sketch5-recovery-controller-2026-11-13-v1`.

1. Contracts for stale snapshots, forced empty-to-search publication, main-source
   priority, and graceful history/call/continuation capacity expiration.
2. Six balanced-color private prefixes, comparing original parent, recovery off,
   recovery on with nonempty main support, and an injected empty-main condition.
   Exact-prefix reconstruction is off-clock only in this engineering fixture.
   Four fixed search iterations check unchanged raw behavior with recovery off
   and with nonempty main support. Optional material guards are bypassed for
   those parity comparisons only; forced-recovery turns and games use the actual
   guards. At least one forced-empty case must exercise real search over witnesses.
3. Eight full60+2safety games, then24fresh180+2balanced-color games against frozen
   Fogitos v5, only if every prerequisite passes. Games start normally and charge
   all work, including initialization and logging.

Use up to twelve disjoint four-logical-CPU lanes, two concurrent initializations,
8GiB per-worker and64GiB aggregate RSS limits under source/compute ownership.
No GPU is needed. Stop new admissions for infrastructure, timing, provenance or
audit failure, preserve already-started outcomes, and never reroll seeds.

At least15/24points with zero forfeits and clean audits is required to advance.
There is no automatic confirmation, default promotion or arena upload. This
screen will measure both strength and whether natural empty-belief recovery
actually occurs; injected qualification successes are not counted as game wins
or natural rescues.

## Completed evidence and limitations

The all-stage job completed at 11:08:00 UTC in 1,028.7 seconds. Supervisor
1523114 was subsequently verified absent. Every synthetic contract and all
24 private qualification turns passed, followed by eight 60+2 safety games
(6W/1D/1L) and 24 180+2 screen games (15W/1D/8L). All 32 games passed rules,
private-input, clock, evaluator-lifecycle and provenance checks with zero
forfeits or logged actor errors.

The independent review is saved in
`results/local-recovery-controller-review-2026-11-13-v1/review.json`.
It verified 758 frozen review artifacts, rehashed 136 local study inputs,
compared 1,247 remote before/after pins, reproduced the game scores, checked
192 injected-qualification witnesses and replayed all 32 naturally used witness
trajectories. An intentionally corrupted witness was rejected. The paired
bootstrap 95% score interval is **43.75–83.33%**. The screen is selected evidence;
its score must not be pooled into fresh confirmation.

Across 1,154 candidate screen decisions the main belief was empty three times.
Recovery was attempted on all three; one attempt restored search over 32
witnesses, and two still required emergency moves. The opponent had four
emergency decisions across 1,158 turns, on its different private trajectories;
this is not a matched causal comparison. The candidate captured 779 checkpoints.
Maximum measured capture cost was 93.7 ms, maximum recovery cost 750 ms and
maximum complete decision time 4.981 seconds. Maximum sampled bot-process RSS
was 536,768,512 bytes; peak aggregate job RSS was 10,253,090,816 bytes.

Concrete private-perspective examples, with truth used only afterward:

- `screen-101380304-black`, ply 45: main count zero; a checkpoint from ply 15
  supplied 32 full-suffix witnesses in 103.3 ms. Normal search chose `Be3-d4`.
  Every trajectory satisfied the known private history, but none matched the
  actual placement. The game was later won; this does not prove recovery
  caused the win. Its final ordinary four-root belief did contain the truth.
- `screen-101380301-black`, ply 107: replay from checkpoint ply 27 exhausted
  750 ms without a current witness. Emergency `Ka8-a7` left the king capturable.
- `screen-101380307-white`: one earlier attempt failed, and the checkpoint later
  expired at the history limit. At the final loss, however, the main belief was
  nonempty (17,404 worlds). This was not a terminal fallback.
- `screen-101380307-black`, ply 59: with 42 main worlds and a seven-pawn material
  advantage, the material/catastrophe guard changed `Kf8-g8` to `Qd6-d5`. The
  independent private-world danger table counted immediate king loss in 6/42
  worlds for the former and 12/42 for the latter. It kept the latter, and the
  actual game ended in a loss. The previously tested monotonic guard remains
  a separate 12.5/24 failure; this example does not authorize silently adding it.
- `screen-101380310-black`, ply 19: the complete 21-world belief included the
  actual placement. `Kd8-c7` was dangerous in 2/21 worlds while many alternatives
  had zero immediate danger in that set. Its estimated continuation value was
  substantially higher, and all guards kept it. The actual game ended in a
  loss. This is a value/risk decision, not exhaustion or an absent true board.

Only two of eight losses had any emergency turn; seven final losing decisions
came from ordinary search, with immediate danger represented in their roots.
The recovery mechanism is useful in one observed case, but cannot explain most
of the score difference. Changed checkpoint costs, deadline-dependent search
and ordinary sampling variation remain plausible contributors. No causal
strength claim, default promotion, package replacement or arena upload follows.
