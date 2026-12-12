# One-transition capture facts for emergency decisions

Isolated prototype; disabled by default and **not integrated** into the bot.
Correctness passed, but the complete 108-history diagnostic failed its usefulness
gate: 49 correct inferences, zero changed emergency choices. See the
[report](../../docs/capture-facts-emergency-review-2026-11-03.md).

- `policy.py` infers a uniquely identified opponent capture from two private
  observations and the recorded own move. Its exact carried-forward facts last
  one decision and enrich only the private emergency scorer.
- `checks.py` audits official transitions, hidden-knight behavior, en passant,
  promotion ambiguity, expiry and default-off parity.
- `study.py` seals private decisions before a separate referee-only audit.
- `exposure_changes.py` explains every immediate-exposure difference between the
  existing private policy and recorded actions. It is post-decision analysis,
  never a playing policy.

Actual observations, main beliefs, legal actions and history are unchanged.
Unknown promotion type is refused; en passant landing differs from victim square.
The wrapper explicitly takes `enabled=False` by default. No posterior or hidden
safety guarantee is attached to these facts.

The completed `macos-misty-capture-facts-2026-11-03-v1.json` and
`macos-misty-emergency-exposure-audit-2026-11-03-v1.json` protocols live under
`../plans/`. Do not rerun their outputs or reuse seeds. The measured emergency
regressions motivate a separate king-blocker hypothesis, not integration of this
failed candidate or a claim of improved game strength.
