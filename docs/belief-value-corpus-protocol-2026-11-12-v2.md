# Fresh private-belief corpus, version 2: inherited memory policy

This separate execution inherits the data design, private inputs, frozen bots,
logging, diagnostic gates, clocks, resources, grouping and stopping rules in
[V1](belief-value-corpus-protocol-2026-11-12-v1.md), with the explicit changes
below. All V1 attempts, seeds, failures and successful games are preserved and
excluded from V2 training. No V1 game is restarted or replaced within that study.

V1's logging qualification and all six short integrations passed. During the
first25parent admissions, two frozen C++ opponents exited before readiness with
`Stockfish deadline`. The new launcher had omitted their previously tested
process-local THP setting. V5 already disables THP in its own launch chain.
This matches the earlier [startup failure and paired intervention](incumbent-startup-repair-2026-11-02.md),
where process-local THP-off produced8/8successful starts against4/8failures in
the default arm. Current failures have no per-engine CPU trace; attribution to
the same allocation mechanism remains an inference, not a new causal measurement.

## Exact changes

- Before each worker, use the existing pinned `benchmarks/misty_thp/launch.py
  --mode off` launcher. It verifies default state, disables THP only for that
  process, verifies state1 and execs the worker. Both bot trees inherit this
  setting. Each worker asserts and records state1 before constructing bots.
  V5's frozen launcher accepts an already-disabled state. No sysfs/global
  setting, binary, strategy, deadline, root count or capacity changes.
- Expand integration to24fresh32ply games: four balanced pairs against each
  of the three opponents, running at the intended parallel resource limit.
  V1 only exercised six simultaneous integration games before using25lanes.
- The match harness checks a saved referee forfeit before opening decision
  telemetry, so an initialization failure retains its primary diagnosis rather
  than adding a secondary missing-metrics exception. It still fails the gate.
- Fresh qualification92100001–92100008; smoke92110001–92110012, bothcolors;
  parent92200001–92200064(v5),92201001–92201064(Adaptive), and
  92202001–92202064(auxiliary), bothcolors, otheractor+1,000,000.
  Split-shuffle seed92300001;40/12/12families per opponent as before.

This is a fresh384game corpus, not a continuation or strength confirmation.
Up to32lanes remains authorized; actual placement depends on available memory
and disjoint core topology. The increased integration stage qualifies this
resource profile. It automatically admits the parents only after all8fixed-work
checks and24integration games pass. Failures stop new admissions with no rerolls.
The original <=50ms logging, clock, legal/private-input, RSS and provenance
checks are unchanged. Capped games remain censored, never draw labels.
No fitting, branching or deployment follows automatically.
