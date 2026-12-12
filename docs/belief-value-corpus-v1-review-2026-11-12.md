# First fresh-belief collection: preserved startup failure

V1 is terminal and independently audited. Eight instrumentation qualifications
and six32ply integration games passed. The first25parent admissions produced
23natural game outcomes and two C++ initialization forfeits; no further parent
was admitted. All384planned slots remain in the protocol, with359unattempted.
Study wall time776.74s,25lanes,50physical cores, zeroGPUs. The study failed.

The final passive review verified43local pins,1155remote frozen source/runtime
hashes before/after,1418logged decisions across the six smoke and23played parent
games, both private wire streams, replay rules and clocks, sample compatibility
and disjoint resources. Maximum logging cost was16.81ms. None of the natural
games was censored. No model or new playing bot was trained or selected.
Review: `results/belief-value-corpus-review-2026-11-12-v1-final.json`.

Both failures happened before move one: native Adaptive in `incumbent-01-black`
and native auxiliary recovery in `auxiliary-03-black`. Their stderr reported
`obscuro: Stockfish deadline`. The collection wrapper had omitted the known
process-local THP policy for these C++ process trees; v5 applies it itself.
This is consistent with the earlier measured startup mechanism, though V1 did
not collect CPU-stack traces to prove identical causation. The auditor then
encountered missing decision-metrics files, a secondary exception after the
referee had already saved the startup forfeits. Both primary failures and this
secondary error are preserved, not counted as strength wins.

The fresh [V2 protocol](belief-value-corpus-protocol-2026-11-12-v2.md) restores
the existing THP-off worker launcher, records its inherited state and expands
integration from six to24concurrent short games. It uses new seeds and new
outputs. All V1 games are excluded from V2 training; none is rerolled.

## A concrete value/decision-quality example

The final v5-versus-v5 game, `parents-v5-02-white`, drew by threefold repetition
after158plies. White's private observation at ply152 contained only its own king.
Black's private observation contained its own queen, bishop, two pawns and king.
Both continued to use search: White had262144retained compatible worlds and
Black had29–30on its final three decisions. There was no empty-belief emergency
in these decisions. Black selected `a6b7`, `b7a6`, `a6b7`; its final raw search
value was0.874686, while White's was−0.944443. The resulting game still drew.

This does not establish that a forced win existed under Black's information or
prove the cause of the repetition. It does demonstrate that high existing search
value and nonempty belief can coexist with failed conversion. A learned model
of this frozen policy's outcomes might calibrate that value downward; that alone
does not teach a better winning continuation. Future action-branch targets and
search integration must distinguish prediction from policy improvement.

Replay evidence:
`results/sketch5-belief-value-corpus-2026-11-12-v1/parents-v5-02-white/replay.json`.
The corresponding `white-belief.jsonl`, `black-belief.jsonl` and per-side metrics
contain private inputs, sampled worlds and raw values; true frames were used
only after decisions in the independent audit.
