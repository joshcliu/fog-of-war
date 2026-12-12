# Frozen neural policy versus a historical Misty checkpoint

The complete Mac screen finished **0/24** against the frozen November 6
combined-correctness Misty checkpoint with en-passant containment. There were
zero forfeits, and the independent review passed all 402 input pins and reproduced
every neural decision. The advancement gate failed. This checkpoint is not
competitive with that search bot despite its earlier neural/rules-opponent gains.
The opponent is not the current Linux Fogitos v5 release. No default or
submission changed; Mac and Linux scores remain separate.

The 24 games took about 19.8 minutes of match time; median length was 36 plies.
The review covered 498 neural decisions, including 21 certificate activations.
Misty used 485 search decisions and one book move, with no fallback. All 24
terminal attacks were hidden from the neural actor; none was privately certified
by the current-view filter. In two losses there was already no king-safe legal
action on the actual board at the final decision. The actor lost its queen in
15 games and 144 pieces in total. These counts diagnose this cohort, not the
potential of all RL architectures or training budgets.

Near-term work returns to the Misty route. An isolated allocation-reduction
overlay for the CFR traversal is prepared, with no build or performance claim
yet; its [diagnostic design](../benchmarks/misty_cfr_workspace/DESIGN.md) requires
exact full-statistics parity before any timing or controller integration. The
existing four-arm learning cohort still finishes unchanged. No extra RL scale-up
or automatic dispatch of the older prepared Linux screen follows this result.

## Actual protocol qualification

The separate opt-in adapter uses the same frozen recurrent model and exact
current-private-view certificate as the 768-game pilot. It has no search or
new learning. All eight full safety games completed, scoring 7/8 against
uniform and capture-first rules, with both colors and short/normal clocks.
There were zero failures. Independent physical-coordinate replay reproduced
all 133 decisions. The slowest charged move was 1.871 ms. Default-off outputs
matched the original bot on a frozen protocol transcript; seven deliberate
audit corruptions were rejected. These are Mac safety results only.

V1 of the safety protocol was never launched: inspection found a missing
assertion for its declared latency limit. The assertion was added before V2
registration, using the same still-unused seeds. No games were rerolled.

## Historical screen failure and repair

The first historical screen completed one game: seed 82010001 as White, a
neural loss after 93 plies. Neither bot forfeited. Its post-game audit then
failed because the referee retains only a 16 KiB rolling stderr tail. The
startup and early decision records had been discarded. The study stopped as
registered; its loss, original replay, partial log and failure remain preserved.

A separate forensic replay reproduced all 47 neural choices from their actual
private histories and original random seed, matching surviving telemetry.
The frozen Misty side passed its full audit: all 46 moves used search, with no
fallback. This reconstruction does not recover the missing original telemetry
and does not turn the failed screen into a qualified result.

The repair changes only local diagnostic retention within the match context:
retain up to the referee's existing 1 MiB stderr limit. Its byte and 4,096-byte
line limits, warnings, game rules, bot programs, clocks and policy weights are
unchanged. A 400-record/91,090-byte contract verifies exact retention, overflow
and line-limit detection, and restoration of the original capture afterward.

V2 uses twelve fresh seeds, 82110001–82110012, each in both colors. The old
played loss stays separate, and all old unused allocations are retired. The
402 input pins include the unchanged 365 original opponent study inputs,
candidate model, complete safety review and prior failure accounting.

## Initial observations and complete-screen decision

At the first four fully audited V2 games, the neural bot had 0/4 points with
zero forfeits. This is partial evidence; all 24 games must finish before
selection. The loss mechanisms are already informative:

- In 82110001 White, the bot lost despite being ahead 34–32 in ordinary material.
  A hidden queen on a5 attacked its king while it played d5xc6. Four actions
  avoided the actual attack, but are not claimed safe across all possible boards.
- In 82110001 Black, Qe7xe4 was chosen with about 66% probability and captured
  next by a hidden bishop. The eventual king attack was also hidden.
- In 82110002 White, the opponent's hidden queen attack left no king-safe legal
  action on the actual board by the final decision. The decisive error occurred
  before that final move; a one-step visible-threat filter cannot rescue it.
- The preserved V1 game also showed sustained material loss: before its final
  queen capture, the neural bot had two pawns against queen, two rooks and pawns.

These are post-decision explanations. Referee truth was never passed to the
playing actor. The current certificate only handles fully visible immediate
attacks; it does not reconstruct hidden threats or evaluate exchanges. The
results provide a practical reason to retain Misty as an active research route,
while the unchanged four-arm Sketch5 learning comparison finishes. No additional
RL scale-up is justified solely by rule-bot or neural-opponent scores.

The V2 advancement rule was 15/24 or better, zero forfeits on either side,
and clean clocks/provenance/private replay. It failed with 0/24. There is no
confirmation or promotion, and these evaluation seeds will not be tuned and
rerun. The separate V1 loss remains in the failed-study ledger.

## Evidence

- [Wire safety protocol](../benchmarks/plans/local-selfplay-certified-wire-2026-11-11-v2.json)
- [Independent wire review](../results/selfplay-certified-wire-terminal-review-2026-11-11.json)
- [Preserved first-screen failure](../results/local-selfplay-misty-screen-2026-11-11-v1/gate.json)
- [Post-failure reconstruction and opponent audit](../results/selfplay-misty-screen-v1-failure-review-2026-11-11.json)
- [Logging repair contracts](../results/selfplay-diagnostic-retention-contracts-2026-11-11.json)
- [Fresh V2 protocol](../benchmarks/plans/local-selfplay-misty-screen-2026-11-11-v2.json)
- [Live progress ledger](../results/local-selfplay-misty-screen-2026-11-11-v2/progress.json)
- [First four private-history analyses](../results/selfplay-misty-screen-private-analysis-2026-11-11-0912.json)
- [Complete gate](../results/local-selfplay-misty-screen-2026-11-11-v2/gate.json)
- [Independent 24-game terminal review](../results/selfplay-misty-screen-terminal-review-2026-11-11.json)
- [All 24 private-history analyses](../results/selfplay-misty-screen-private-analysis-complete-2026-11-11.json)

