# Streaming recovery confirmation — completed results

The unchanged candidate scored **48.5/100** against frozen Fogitos v5:
38 wins, 21 draws and 41 losses, with **zero forfeits**. Its paired 95%
bootstrap interval is **39–57.5%**. It failed the preregistered requirement of
60 points and a lower bound above 50%. The selected 15.5/24 screen is retained
separately; it is not pooled into this confirmation. No replication, default
promotion, release replacement or arena upload follows this result.

The existing submission remains `dist/fogitos-selected-2026-11-13.zip`, identical
to the previously deployed local v5 / arena v4 archive. The recovery code and
native library remain a reproducible research checkpoint, not a qualified new
submission. Passing engineering checks and reducing emergency decisions did not
establish stronger play.

## Execution and independent review

Job `sketch5-recovery-confirmation-2026-11-13-v1` finished on November 13 at
11:37:41 UTC after 1,389.9 seconds. Supervisor 1572175 was verified absent at
11:37:59 UTC before fetching. All 100 original balanced-color games finished
at 180+2 on up to 24 disjoint four-logical-CPU lanes. There were no rerolls,
source changes, actor errors, failed admissions or clock/provenance failures.
All 200 initializations passed the two-slot admission audit.

The independent reviewer checked 1,716 saved artifacts, 145 local source pins,
and 1,256 remote before/after identities. It reconstructed all moves and both
private observation streams, reproduced the terminal outcomes and paired
interval, checked decision clocks and guards, and replayed all 776 published
recovery witness trajectories. An intentionally corrupted witness was rejected.
Maximum logged decision time was 4.981 seconds, charged time 4.986 seconds,
checkpoint copying 104.9 ms, and recovery 750.1 ms. Maximum sampled bot-process
RSS was 538,914,816 bytes. These are measurements of this parallel research
environment, not proof of equivalence to arena hardware.

## What recovery accomplished

Across 4,971 candidate decisions:

- The ordinary main belief was empty on 59 turns.
- Recovery was attempted on 43 turns and supplied searchable witnesses on 31.
- Those 31 turns all used normal search; the actual piece placement was present
  in the recovered set on eight of them, established only after the decision.
- Twenty-eight turns still required emergency moves. The opponent had 52
  emergency moves across its 4,968 decisions on different trajectories; this is
  a descriptive comparison, not a paired causal reduction.
- There were 3,436 checkpoint captures. Their costs and the changed allocation
  of turn work can affect play even in games without recovery.

Recovery supplied search in eight games: two wins and six losses. That selected
subset is not a strength estimate: difficult positions cause recovery to run.
Thirty-seven of the 41 losses had no emergency turn, and 34 final losing
decisions came from ordinary search with immediate king danger represented in
the sampled roots. These counts do not prove those positions were savable.
They show that empty-belief fallback is insufficient to explain the weak score.

## Concrete private-perspective examples

- **A useful reconstruction:** `confirmation-221700020-white`, ply 84. The
  main queue was empty. Replay from the exact checkpoint at ply 52 supplied
  four history-compatible boards, including the actual placement in the
  post-decision audit. Search chose `Bd2-a5`; all four boards assigned zero
  immediate king danger to that move. Four turns used recovery in this game,
  which was eventually won. This is a mechanism example, not evidence that
  recovery caused the win.
- **Material loss preceded exhaustion:** `confirmation-221700036-black`,
  ply 9. With an exact 966-world main belief, the candidate played `Qd8xd5`
  and lost its queen to `Nc3xd5`. The knight on c3 was hidden in its private
  observation, but was represented in three of the 32 search roots. Recovery
  first ran at ply 49, long after that loss. Eight later recovery calls
  supplied witnesses, none containing the actual placement, before the fixed
  call limit expired. The final position was down 22 material points and used
  an emergency move. Extending the recovery limit alone would not establish
  a remedy for the earlier decision.
- **An early uncertainty tradeoff:** `confirmation-221700039-white`, ply 6.
  After `1.e4 d5 2.exd5 Qxd5 3.d4 Qa5`, search chose `Bc1-e3` and lost.
  Its complete eight-world belief included the actual position. The independent
  danger table assigned 1/8 immediate-loss risk to the chosen move, tied for
  the smallest risk of any legal action; no action was safe in all eight
  worlds. All guards completed and retained the search move. The hidden queen
  on a5 was the dangerous reality. This is not a missed zero-risk escape or
  an exhaustion bug; it motivates examining how plausible histories and
  continuation values are weighted, without tuning on this one outcome.
- **Ordinary-search win:** `confirmation-221700001-white`, final candidate
  turn at ply 90. Search chose `Kc5-b4` from a complete 12-world belief that
  included the actual placement. None of the 12 roots exposed an immediate
  king capture, there had been no recovery attempt, and the game was won.

The prior guard follow-up also found that a lower estimated danger fraction
can remove danger in one actual position and introduce it in another. A blanket
guard or a mixture of unsuccessful features is therefore not supported by this
confirmation. Keep the existing release and use a separate protocol with fresh
evaluation data for any further change.

## Evidence

- Protocol: `benchmarks/plans/sketch5-recovery-confirmation-2026-11-13-v1.json`.
- Unmodified preregistration: `docs/recovery-confirmation-2026-11-13.md`.
- Full study: `results/sketch5-recovery-confirmation-2026-11-13-v1/`.
- Review protocol: `benchmarks/plans/local-recovery-confirmation-review-2026-11-13-v1.json`.
- Independent review and descriptive cases:
  `results/local-recovery-confirmation-review-2026-11-13-v1/`.
- Candidate identities: `submission/recovery-candidate/candidate.json`.

The separate top-20 public replay collector remains a data-only job. Its output
must be audited and grouped against all previously consumed families before
any new inventory-conditioned model evaluation. No model fitting or playing
integration is launched by this confirmation. The top-five goal remains active;
both recurring automations remain paused.
