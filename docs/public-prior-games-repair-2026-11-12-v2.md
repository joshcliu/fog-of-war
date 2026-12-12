# Public-prior games V2: wire-clock audit repair

V1 finished all eight already-started safety games, scoring 3/8 against Uniform
(three wins, five losses), with zero forfeits. Every game failed the post-game
feature-equality assertion because the official prompt formats clocks to nine
decimal places and replay frames round them to six. No strength screen launched.
Preserve V1's failed terminal, all outcomes, logs and registered-sources.zip.

The repaired auditor first bounds the recorded wire clock against the replay
clock to 0.501 microseconds, then reconstructs features using that actual wire
clock. All other feature fields still require exact equality. A passive re-audit
of all eight saved games passes every private-history, legal-action, clock,
proposal and terminal-outcome check. This does not retroactively pass V1 or turn
its short-clock score into strength evidence. Add a positive rounded-clock fixture
and retain all eight negative controls for the next remote preflight.

V2 changes no bot, model, native build, sampling, turn-budget or scoring policy.
Fix the read-only status reader's exact supervisor filename as well; the first
reader checked prior_worker.py instead of prior_games_worker.py and incorrectly
reported process absence. The corrected independent reader verified the actual
supervisor and its final exit. No duplicate job was started.

Keep all criteria and resources from [V1](public-prior-games-2026-11-12-v1.md).
Use new output and fresh pair seeds 95400001–95400004 for eight safety games,
95410001–95410012 for24against Uniform and95420001–95420012 for24against frozen
v5. Qualified artifacts and all candidate wire/controller hashes remain fixed.
No reroll, tuning, default change, automatic confirmation or arena upload.
