# Current-endpoint-first scheduling: mechanics qualification

The isolated scheduler passed 192 exact-distribution comparisons on 12 fresh
fixtures, two priors and eight service schedules. The independent Python-rule
and queue-phase reader checked 714,763 service boundaries and 4,184 full readouts.
All 24 fixed-service default-off comparisons matched the frozen parent binary's
snapshots, bounds and counters. All 24 retired-source recreation checks passed.

The candidate selected catch-up work 4,723 times, broad probability refinement
324,843 times and oldest-work fairness service 47,035 times. For each saved
one-service boundary the independent reader checked the deepest pending depth
when current support was empty, the return to refinement after support appeared,
and the unchanged eighth-service fairness rule. Zero-time calls and non-service
retirement boundaries preserved counters. Two corrupted probability-evidence
controls were rejected. Capacity denial and later resumption passed with the
candidate schedule selected.

The new kernel is a separate fork of the qualified quiescent-retirement kernel.
It adds a depth/probability ordered index and schedule 5. It changes service
ordering, not transition probabilities, evidence filtering, normalization or
retention of unfinished contributions. A first completed board is explicitly
not treated as a reliable posterior: the unfinished-mass bound still applies.

Largest final support was 2,365 states. Maximum case time was 108.2 seconds,
including independent diagnostics and eight full schedule executions. Maximum
child peak RSS was 112.4 MiB. These do not measure real-game turn performance.
The comparisons use floating tolerance 1e-10, not certified interval arithmetic.
No playing-strength claim, default change or arena upload follows.

Supervisor 1041838 completed successfully at 23:12:58 UTC and was verified absent
at 23:13:11. Local artifact/arithmetic audit verified 156 source/input pins and
247 sealed artifacts. Native binary SHA256:
`af98bcd8c24645b5f5889bd9627d1083e0ed51ec5d4329588237d05b78799963`.

The next registered study compares the frozen mass-priority parent and catch-up
candidate on 24 fresh archived private streams, at the same clock and measured
memory budget. It charges additional index and diagnostic readout costs, records
pending work by depth, and keeps the prior usefulness and prediction gates.

- Mechanics protocol: `benchmarks/plans/sketch5-endpoint-first-mechanics-2026-11-17-v1.json`
- Local receipt: `results/local-endpoint-first-mechanics-review-2026-11-17-v1.json`
- Independent evidence: `results/sketch5-endpoint-first-mechanics-2026-11-17-v1/`
- History protocol: `benchmarks/plans/sketch5-endpoint-first-histories-2026-11-17-v1.json`
