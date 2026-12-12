# Development-data belief coverage

Passive, outcome-blind census of all 335 completed development games from the
failed-timing corpus V2. All five logging-time violations remain included; this
does not change that study's failed engineering status. The fresh held-out
cohort was not used. No model, architecture or selection gate was changed.

| Decision phase (ply) | Records | Median retained boards | Median logged sample | Median searched roots | Empty belief | Incomplete enumeration |
|---|---:|---:|---:|---:|---:|---:|
| 4–39 | 7,448 | 203.5 | 203.5 | 32 | 85 | 896 |
| 40–79 | 6,770 | 205 | 205 | 32 | 164 | 911 |
| 80–200 | 3,926 | 318.5 | 256 | 32 | 26 | 886 |

Across 18,144 eligible records, 12,690 (69.94%) have a larger logged
sample than the searched-root count. The independent logged sample is not
necessarily a superset of the search roots. This supplies additional possible
positions to the diagnostic model; it does not establish that they are useful,
that the true board is present, or that retained worlds have calibrated
probabilities. Marginal and joint model arms receive the same samples.

Empty beliefs account for 275/18,144 (1.52%) eligible records.
Nonempty beliefs can still be incomplete or miss important possibilities. The
90th percentile of retained population is 23,565 early, 18,834 middle and 86,194
late, while the searched-root count is at most 32. These descriptive counts do
not identify causes of losses or establish how much search breadth is optimal.

Evidence: `results/belief-value-development-coverage-2026-11-12-v1.json` pins
every consumed private-record file. It records no outcome-derived selection.
