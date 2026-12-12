# Material-prune king-risk correction: bounded diagnostic

The completed public-prior game cohort failed both strength gates. Its private
telemetry exposed an inherited catastrophe-prune defect: king-fatal worlds do
not contribute to material loss, so material replacement can select a move
that exposes the king in every sampled world. The later value band can contain
no eligible escape. This is separate from learned exploration and belief loss.

Test one opt-in change on the exact frozen Fogitos v5 Python sources and native
runtime: material replacement candidates must have immediate king risk no larger
than the guard's input move, measured using the same sample and risk function.
Keep the existing material thresholds, sampling, mixed-strategy resampling,
king-value band, king floor, short-circuit optimization and atomic cancellation.
If no material-safe candidate meets the bound, retain the input before the
ordinary king step. The king step already redirects only to strictly lower risk.
Disabled mode delegates to the frozen short-circuit implementation.

This does not guarantee actual survival, calibrate sample fractions, repair
standard-chess castling eligibility, or make the material objective globally
optimal. It enforces a local invariant: a material-protection step cannot increase
the immediate king-risk estimate it has just computed. No default changes.

First run deterministic synthetic risk-table contracts: one explicit fatal
replacement example plus 256 seeded tables, both adaptive/static material modes
and singleton/mixed strategies. Independently calculate output risk from the
injected tables. Require parent/off move and RNG parity, no candidate risk
increase, the fatal example fixed, and forced interruption retaining the input
and restoring RNG. Test immediate king wins and unsupported actions separately
before claiming full playing integration; this study does not integrate a bot.

Then inspect all completed changed catastrophe-prune invocations in the 56-game
public-prior V2 corpus, plus the first complete unchanged invocation per actor.
Selection uses the recorded guard transition, never game result. Canonical
private legal actions, values, own observation and recorded search roots are the
only candidate inputs. Any ineligible record and reason must remain in the
export ledger. Reconstruct private features from that actor's observations and
own moves; verify every sampled root agrees with its current private view.
The saved 32-root search sample substitutes for the unrecorded 1,000-root prune
sample, so these are development component replays, not exact live reproductions.

Compare parent, disabled and corrected functions on every retained context under
the production profile, with singleton and mixed strategies. Require exact
parent/off action, RNG and sampling parity; legal outputs; zero corrected-output
risk increases under an independently computed same-sample risk table; unchanged
frozen inputs; and at least one demonstrated adverse parent redirect corrected.
Two deterministic cancellation locations per context must restore the input and
RNG. All failures remain recorded; no retry, context substitution or strength
game follows a failed gate. Register seeds before running.

Run on Sketch5 under source/compute locks, up to 24 disjoint four-logical-CPU
lanes, one Python process per case, 2 GiB per-process RSS, 64 GiB aggregate, a
120-second case timeout and one-hour study wall. No Stockfish process, model
inference, native rebuild or GPU is needed. Record resource usage and hashes.
Passing mechanics only permits a separately registered full-turn integration
and fresh safety/strength study; it does not automatically launch games or
promote the prior candidate.
