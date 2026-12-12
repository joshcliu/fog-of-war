# Learned exploration proposals: first on-policy comparison

The separate foundation V2 passed native/default-off parity, scope/RNG contracts,
model portability and eight fresh private histories. All Learned-versus-Uniform
final moves were identical in those short comparisons despite changed analysis.
Playing benefit is unknown. This study asks whether the fixed learned root
proposals improve full-game decisions at the same total clock.

Freeze the exact qualified candidate native build and Current seed 95110001,
validation epoch 36, converted JSON weights. No training, retuning, further
sampling-mixture changes or historical replay selection occurs. The actor uses
only its own wire observations and recorded own moves. Proposals affect only
expansion at the exploring player's current root, with mixture .25 and positive
support for all legal actions. Internal selection, equilibrium updates, beliefs,
leaf evaluation and final commit remain the frozen v5 implementation.

The Uniform control computes the same frozen network and then replaces its
distribution by uniform probabilities; it therefore pays matching encoding and
inference costs. Each actor subtracts measured preprocessing from the parent's
ordinary turn allowance, preserves the actual clock input, and records total
decision time. No GPU is used for playing. Frozen v5 is the second opponent,
launched directly from its unchanged release payload.

Run auditor corruption and startup-admission contracts first. Then play eight
short-clock safety games against Uniform, 30+.5, balanced colors with seeds
95300001–95300004. Require eight natural completions, zero forfeits/protocol or
integrity errors, no evaluator restart/hard kill, and prior activation in at
least four candidate games. Ordinary bounded search checkpoints and empty-belief
emergency moves are counted, not concealed. Any failure stops new admission;
already running games finish and their outcomes remain in the ledger.

After safety passes, run both complete 24-game screens: Learned versus Uniform
at pair seeds 95310001–95310012, and Learned versus frozen v5 at pair seeds
95320001–95320012. Each seed is played in both colors. Normal clock is 180+2,
with no fixed-iteration limit; max800 plies is a diagnostic guard, not a valid
strength draw. Both screens finish before selection. Count all played outcomes
and failures. Advancement requires at least15/24 points in each comparison,
zero forfeits on either side and clean private-input, clock, source/model and
runtime audits. No automatic confirmation, default change or arena upload.

Use up to24 disjoint four-logical-CPU lanes on Sketch5, placement chosen once
from measured availability. Parent owns source and compute locks. Two serialized
Stockfish startup slots preserve the ordinary15second handshake. Each game
process tree has an8GiB active RSS guard and a3600second watchdog; the supervisor
enforces64GiB aggregate RSS and a4hour wall. Reduce actual lanes for available
memory, reserving32GiB for the host. Do not change other users' processes.
Both sides are suspended between their turns. Record concurrency, load, clocks,
work, failures and process identities; this does not claim arena equivalence.

Replay audit independently reconstructs every legal move, private observation,
feature object, clock charge and terminal outcome. Proposal probabilities must
retain all legal actions and normalize; selected proposal keys must be legal.
Check inference subtraction, decision allowance plus.15s overshoot tolerance,
and a2s transport/logging discrepancy limit. Preserve logs before auditing.
Inspect meaningful losses and representative wins after the complete screen.
No strength conclusion follows from safety, partial scores or changed analysis.
