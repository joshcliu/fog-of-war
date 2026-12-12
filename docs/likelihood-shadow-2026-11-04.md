# Prospective likelihood advisory: availability pilot

The new advisory passed its preregistered availability and integrity pilot. It
produced current, nonuniform weights on all 28 sampled turns in two fresh capped
games. **This does not establish better decisions or playing strength.** The
actual board was absent from eight sampled forecasts, and immediate king-risk
Brier error improved only 0.27%. No playing bot used these weights.

## What was tested

[Protocol](../benchmarks/plans/macos-misty-likelihood-shadow-2026-11-04-v1.json),
[runner](../benchmarks/misty_likelihood_shadow/study.py),
[advisory](../benchmarks/misty_likelihood_shadow/advisory.py),
[collector](../benchmarks/misty_likelihood_shadow/collector.py).
Output: `results/macos-misty-likelihood-shadow-2026-11-04-v1`.

The earlier observation-prior coverage failure remains failed. This separate
component explicitly returns unsupported for missing support, missing/stale
private endpoints or deadline expiry; it never replaces the bot's belief or
presents an all-OTHER forecast as confidence.

Two local Mac games used seed 2002101 with balanced colors, idle-budget Misty
versus the earlier opening-only Resolve controller. Both used eight search
iterations, ordinary 180+2 clocks and a 64-ply diagnostic cap. These are fixed-work
collection games, not the Linux normal-search strength cohort. Both reached the
cap with zero forfeits and zero emergency decisions. Their draws are not strength
evidence.

After each already-chosen move at seven registered plies per side, an independent
random stream sampled up to 256 distinct current worlds. The parent/off/on
fixed-work fingerprints agreed in move, search roots, policy, tree size, guard
values and RNG state. Sampling never advanced or changed the enumerator.

Each isolated forecast received only those roots, our move and private history
through the observation after our move. It enumerated hypothetical opponent
replies using the unchanged native private-observation policy. All forecasts
were sealed before the next observation was opened for conditioning; all
posteriors were sealed before actual opponent moves or boards were opened.

For compatible successors, advisory weights are half uniform distinct-state
mass and half normalized model transition mass. Uniform-legal-move transition
weights are also retained as a control. This is a **one-step advisory from a
uniform sampled parent**, not a cumulative trajectory posterior. No coefficients
were fitted. The uniform floor is conditional on represented support and cannot
restore a missing world.

## Result and limits

All 16 subprocesses, 771 source pins, clock/protocol audits and final prediction/
posterior seals passed. The pilot required at least eight supported posteriors
and at least one nonuniform posterior; all 28 satisfied both properties. There
were no censored or unsupported queries in this sample; synthetic contracts
exercised unsupported and stale cases.

| Measure | Result |
| --- | ---: |
| Actual board represented among forecast successors | 20/28 |
| True-board weight above/below uniform when represented | 10/10 |
| Mean immediate king-risk Brier, uniform | 0.0321644 |
| Mean immediate king-risk Brier, advisory | 0.0320783 |
| Largest telemetry overhead | 1.10 ms |
| Median complete offline forecast | 107 ms |
| Slowest complete offline forecast | 1,162 ms |

The eight missing cases all sampled 256 worlds from larger retained sets
(566–59,313 worlds). Absence from this small sample does not establish absence
from the full main belief. Conversely, a nonempty, observation-compatible
posterior does not certify that the actual board is represented. Both points
matter before using the advisory for pruning or confident risk estimates.

At White-idle ply 56, the actual successor received 3.19 times its uniform mass;
at White-opening ply 33 it received 0.72 times uniform. These were chosen after
results as the largest increase/decrease among represented truths. They are not
validation selections. The fixed-work pair is one seed group, so no significance
or population-strength conclusion follows from the 28 correlated queries.

The Python enumeration cost can consume a substantial part of a turn. A larger
prospective study and a budget-aware implementation need separate protocols
before any model-enabled strength games. Existing Resolve severity weighting
and opponent-reach weighting must be audited separately to avoid inadvertently
changing the objective twice. Persistent belief pruning remains unchanged.

## Concurrent Linux cohort

Fetched progress at 04:20:26 UTC November 4 records 28/72 strength games:
early 4/8, shield 2.5/10, captor 5/10, zero failures. All 24 safety games passed.
The worker was live at the preceding status check and was waiting for host
readiness in the fetched snapshot. No remote sources, flags or default changed.
