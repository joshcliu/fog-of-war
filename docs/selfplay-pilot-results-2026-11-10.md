# First recurrent self-play pilot

Both independently initialized policies learned useful play against the fixed
simple opponents. This is a successful learning diagnostic, not an arena-strength
result. The first seed's final checkpoint remains the preselected candidate for
subsequent qualification; the second seed is replication evidence and was not
chosen because it scored better against the capture bot.

| Training seed | Opponent | Initial points / 64 | Final points / 64 | Paired rate improvement, 95% bootstrap interval |
| --- | --- | ---: | ---: | --- |
| 75010001 | Uniform legal | 33 | 64 | +48.4 pp [35.9, 60.9] |
| 75010001 | Visible capture | 4 | 42 | +59.4 pp [45.3, 71.9] |
| 75010002 | Uniform legal | 34 | 63 | +45.3 pp [34.4, 56.3] |
| 75010002 | Visible capture | 5 | 47 | +65.6 pp [51.6, 78.1] |

The 512 allocated evaluation games all completed with legal actions. Colors
are paired within seeds, and initial/final checkpoints intentionally use the
same held-out seed pairs. Intervals concern improvement over each seed's own
untrained policy; they do not measure performance against our historical bots
or pool the two seeds as independent games. These games have no clock.

Training completed 250,403 and 252,437 learner decisions in 7,616 and 8,640
games, respectively. Every completed batch contributed both players' private
trajectories. There were 119 and 135 updates, outcome-only rewards, no Stockfish
teacher and no referee state in the actor or critic. Training took 1,961.8 seconds
and evaluation 11.5 seconds, under the registered one-GPU/eight-physical-core
profile. The worker's observed peak aggregate RSS was 1,855,672,320 bytes; that
is a process-tree observation, not a GPU-memory or deployment bound.

The independent terminal review verifies all 23 source pins, model hashes,
complete training ledgers and the evaluation allocation. Passive replay of all
16,256 training games and 512 evaluation games matches the course referee.
The evaluation audit additionally reconstructs every private feature-history
digest from observations and own moves without loading a policy. No bot or
infrastructure failure is recorded. This does not independently reimplement
the referee's rules or reproduce the arena sandbox.

## What the games show

The first seed's final model beat the uniform bot quickly: median 11 plies,
versus 31 for its untrained model. Its first predetermined capture-opponent win,
75510101 White, opened e3, c3, Qh5. The opponent's f-pawn move opened a hidden
diagonal, and its subsequent e-pawn move left its king capturable. The policy
has learned an effective attacking pattern; this opponent cannot reliably
infer and defend that hidden attack.

The first predetermined loss, 75510103 White, shows a different limitation.
After c3 and Qb3, the policy chose Qxg8 with probability 0.99795, taking a visible
knight. The rook on h8 was not visible before that decision and recaptured the
queen. Late in the same game the opponent knight was observed on e5 immediately
after our bishop moved to f4. It disappeared on the opponent's next turn. Our
policy moved the bishop back to e3 while its king on f2 became capturable by
the now-hidden knight on d3. The final private observation did not reveal that
attacker; this is not an obvious visible-check omission or an empty-belief error.

Across the first seed's 22 capture-opponent losses, four last moves have the
audit's privately certifiable danger label. Across the second seed's 17 losses,
two do. Most remaining last-move losses therefore cannot be explained by that
narrow visible-threat label. They still may involve earlier errors, weak memory,
poor hidden-threat prediction or insufficient training; these data do not isolate
which mechanism caused them. Referee-truth safe alternatives are post-decision
analysis, not information available to the policy.

The value estimates were trained against self-play opponents and are not
calibrated predictions against these different rule opponents. Near-zero opening
values despite many uniform-opponent wins should not be called a value bug
without conditioning on the opponent distribution.

## Next action

Both fixed final checkpoints and their exact sources are preserved. The separate
sequence-encoder diagnostic passed three contracts but failed its post-update
policy-equivalence gate after 128 steps per arm. It was not integrated; the
runner did not save the exact failed disagreement or timings, so no speedup is
claimed. The original learner remains unchanged.

The preselected first seed passed trained CPU/GPU transcript parity on eight
fixed reference games: maximum selected-action probability error 4.54e-7.
All eight fresh subprocess safety games completed, 8/8 against uniform legal
moves, without forfeits or protocol failures. The independent audit verifies
48 private decisions and the actual queued input streams. Charged moves were
about 3 ms, maximum 5.52 ms; sampled bot RSS peaked at 462,884,864 bytes.
This uses the frozen training dependency versions on CPU and process-group
suspension, not the complete arena sandbox.

A separate 24-game, 180+2 screen against frozen Linux Adaptive stopped on its
second attempt. Game 75810101 White was a clean 55-ply neural loss. In the
Black attempt, Adaptive exited before ready with `obscuro: Stockfish deadline`;
the neural process had not started. The runner recorded the opponent forfeit
and stopped. This is 0/1 played with one separate forfeit award, not a valid
strength screen. All 36 pins and the first game's private inputs, decisions,
clocks and process isolation passed independent audit. No failed seeds will
be rerun and the unplayed allocation remains stopped.

In the played loss, the neural policy moved its knight to f7 and lost it to
the hidden king. It later chose Qb3xe6 with probability 0.8696, taking a bishop
but allowing Kf7xe6. At the last move it selected Rb1xb4 with probability
0.9995 while a hidden queen on h1 threatened its king. The true board has
Be2-f1 as an escape, but that is post-decision evidence, not a claim that the
move was safe across every board compatible with its private history.
The opponent recorded zero fallbacks; neural moves cost median 2.665 ms and
maximum 4.278 ms. These errors motivate improving the learned policy; one game
does not establish forgetting or opponent coadaptation as the cause.

The next bounded preflight adds independently recurrent frozen opponents to
the training collector. It exports no playing checkpoint and tests privacy,
on-policy replay, frozen weights and throughput. A later current-only control
versus historical-opponent mixture will isolate the diversity hypothesis.
Historical opponent sampling is inspired by [OpenAI Five Appendix N](https://arxiv.org/html/1912.06680v1),
not a reproduction of its complete recipe. Default and arena bot stay unchanged.

Evidence: [training protocol](../benchmarks/plans/sketch5-selfplay-pilot-2026-11-10-v1.json),
[terminal review](../results/selfplay-pilot-terminal-review-2026-11-10.json),
[evaluation audit and representative games](../results/selfplay-pilot-evaluation-audit-2026-11-10.json),
[training audit](../results/selfplay-pilot-terminal-training-audit-2026-11-10.json),
[raw evaluation](../results/sketch5-selfplay-pilot-2026-11-10-v1-evaluation/gate.json).

CPU evidence: [independent review](../results/selfplay-cpu-wire-terminal-review-2026-11-10.json).
Historical screen: [frozen protocol](../benchmarks/plans/sketch5-selfplay-adaptive-screen-2026-11-10-v1.json).
Its [failure review](../results/selfplay-adaptive-screen-terminal-review-2026-11-10.json)
preserves both attempts. New [opponent-pool preflight](../benchmarks/plans/sketch5-selfplay-league-preflight-2026-11-10-v1.json).
