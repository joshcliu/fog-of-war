# Direct sighting inputs for a recurrent playing policy

The [private belief predictor](selfplay-sighting-belief-2026-11-11.md) improved
with explicit last-sighting inputs, but still underestimates some fatal hidden
attacks. This separate experiment tests those inputs directly in PPO. It does
not deploy that predictor, add a danger override, or implement search.

[Registered protocol](../benchmarks/plans/local-selfplay-sighting-policy-2026-11-11-v1.json),
SHA-256 `a80440d5ea5cbfadaba63c088cac7dccb8e9124e38baebf5d10d5567992b980f`,
pins 34 inputs. It is a deliberately local diagnostic, separate from the live
four-arm Sketch5 opponent-pool study. No remote sources were uploaded.

## Representation and controls

Both arms copy the same frozen 500k-decision continuation and enlarge only the
first convolution's inputs. Nine extra input channels start with zero weights,
preserving the parent's initial move probabilities and values. The candidate
gets stale observed contents and age; the control gets nine zeros. Both retain
recurrent memory, equal parameter count and identical PPO settings. Input mode
is part of the model digest and checkpoint format.

The cache travels inside each player's explicit recurrent state. It has no
global mutable game state. During optimization it is rebuilt from the complete
private observation prefix, as is the learned memory. Its entries do not assert
current piece locations. Six integration contracts passed: initial parity,
cache equivalence, prefix and game isolation, checkpoint/mode integrity, actual
complete-game behavior replay and PPO gradients, and invalid state rejection.

## Fixed pilot

Control then candidate each train through the first complete batch crossing
100,000 new learner decisions. Half of the balanced-color allocation pairs face
the frozen parent; half face the current policy. Only designated learner episodes
train, using terminal +1/0/-1 rewards. There are no hidden-board labels or
auxiliary objectives. Adam is reset for both arms. All partial data and budget
overshoot count; there is no checkpoint selection or resumption.

Only after both arms finish, their fixed final checkpoints play 768 fresh
unclocked diagnostic games:

- 256 candidate versus control.
- 128 per arm versus the frozen parent.
- 64 per arm versus each of uniform-legal and capture-priority rules.

The complete diagnostic gate requires at least 55% candidate points against the
control, at least 50% against the parent, and no rule-opponent regression greater
than five percentage points. Paired intervals are reported. A pass supports
independent training-seed replication and standard-clock historical-opponent
qualification, not a default change or submission.

One Torch CPU thread, a 4 GB RSS guard, 45-minute per-arm caps and a 100-minute
overall watchdog bounded the pilot. It acquired the local compute lock. The
completed study and independent terminal review are recorded below.

An early broad seed-range check caught unrelated old seeds 81390001/81590001.
The exact reserved ranges exclude them; exact game, allocation, optimizer and
bootstrap seed checks passed before registration. No job or plan existed during
that preparation check, and no experiment was rerun.

## Completed result: performance gate failed

Both arms and all 768 evaluation games completed without execution failures.
Control trained 100,277 decisions in 4,160 games and 65 updates; sighting trained
101,589 decisions in 4,096 games and 64 updates. The whole study took 532 seconds
with peak parent RSS 835,338,240 bytes. The unequal overshoot is the declared
whole-final-batch rule, not extra outcome-dependent training.

| Comparison | Points | Point rate | Paired 95% interval |
| --- | ---: | ---: | ---: |
| Sighting versus matched control | 113/256 | 44.14% | 37.70–50.59% |
| Control versus frozen parent | 75/128 | 58.59% | 49.61–67.58% |
| Sighting versus frozen parent | 71.5/128 | 55.86% | 46.88–64.84% |
| Control versus uniform legal | 62/64 | 96.88% | — |
| Sighting versus uniform legal | 63/64 | 98.44% | — |
| Control versus capture priority | 47/64 | 73.44% | — |
| Sighting versus capture priority | 47/64 | 73.44% | — |

The candidate failed the required 55% head-to-head threshold. The execution
gate's `passed: true` means clean completion; `diagnosticSignalPassed: false`
is the performance decision. Neither checkpoint advances from this pilot.
This is one training family in local, unclocked games. It does not show that
sighting memory can never help, or establish either model's strength against
Misty or the arena population. The successful separate prediction experiment
does not override this negative playing result.

The [independent terminal review](../results/selfplay-sighting-policy-terminal-review-2026-11-11.json)
verified all 34 pins, complete training ledgers, checkpoint bytes and mode
metadata, and both players' choices in every evaluation game. It replayed
17,154 candidate decisions from their private histories; maximum probability/
value reproduction error was 0.0000237. It did not retrain the optimizer or
replay intermediate training weights. Both final checkpoints and their hashes
remain in the original output and review.

## What the losses suggest

The [passive loss review](../results/selfplay-sighting-policy-loss-analysis-2026-11-11.json)
found that, among 142 candidate losses to its control, 72 had an attacker seen
earlier but now hidden, 51 had attackers never seen, and 19 had danger certified
by the current private view. Thirty-four involved a hidden attacker seen within
four plies. These are outcome-selected descriptions, not a causal attribution
to the added channels or a measure of calibrated threat probability.

In game 81400015, White at ply 38 played h4-h5 with probability 0.684. The enemy
queen had been seen on c7 three plies earlier; referee replay places it on b4,
attacking the king on e1. Storing the old location did not produce an appropriate
response to its possible movement. Conversely, game 81400413 had no king-safe
move in the true state at the final decision: that loss cannot fairly be blamed
only on the final choice. Referee piece identity and alternatives were used
after decisions solely for analysis, never as policy inputs.

Preserve the failed pilot without more training, changed gates or seed rerolls.
Finish the independent Sketch5 opponent-pool comparison, then prioritize a
qualified historical-search-bot comparison before adding further RL features.
The user also reopened the Misty issue route; its existing controlled-growth
and tactical-refresh candidates should be assessed from their retained safety
evidence, with separate protocols for any strength screens.
