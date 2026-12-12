# Deeper search plus refinement: implementation and diagnostic limits

The opt-in composition is implemented. On two fixed-work seeds it expanded to
depths eight and nine instead of three, then completed 1,024 equilibrium updates
where descendant search alone stopped at 224. Its original registered gate
nevertheless **failed**, so no safety or strength games launched. Separate fresh
deadline checks passed, without reopening that gate.

## Exact candidate

[Configuration](../benchmarks/misty_deep_refinement/configuration.py),
[entrypoint](../benchmarks/misty_deep_refinement/adapter.py),
[probe](../benchmarks/misty_deep_refinement/probe.py),
[runner](../benchmarks/misty_deep_refinement/study.py).

The parent is frozen idle-budget Misty. `--deep-refinement` combines two existing
mechanisms: `kluss_k=2` becomes `None`, allowing all forward descendants of the
same sampled roots; the 8,192-node limit freezes growth while solving continues
on the completed tree. Root count 32, retained-belief cap 262,144, Stockfish,
guards, memory limits, coalesced scans and turn-budget formula remain unchanged.
The flag defaults off and delegates to the original parent. An isolated Python
overlay changes exactly two files, reusing the frozen native binary.

## Registered composition result

[Protocol](../benchmarks/plans/macos-misty-deep-refinement-2026-11-04-v1.json).
Output: `results/macos-misty-deep-refinement-2026-11-04-v1`.

Sixteen sequential local processes passed execution/provenance checks, with
775 pins and peak RSS 506,101,760 bytes. Two parent/off eight-iteration parity
pairs matched exactly. The five-arm comparisons used identical private input,
starting RNG and 32 root FENs from the same development history. Requested work
was 1,024 iterations, still subject to the ordinary five-second turn ceiling.

| Seed | Parent iterations / nodes | Descendant only iterations / depth | Refinement only iterations | Combined iterations / depth / nodes |
| --- | --- | --- | ---: | --- |
| 2012001 | 1,024 / 6,061 | 224 / 8 | 1,024 | 1,024 / 8 / 7,959 |
| 2012002 | 352 / 7,641 | 224 / 9 | 1,024 | 1,024 / 9 / 7,937 |

Parent maximum expanded depth was three in both cases. The combined arm had 25
post-freeze checkpoints in each. All arms chose `d7d5`; these are mechanism
measurements in one opening context, not evidence of tactical improvement.

The declared gate required standalone refinement to activate and improve the
iteration count on **both** seeds. It did not activate on 2012001 because the
parent never reached the cap. Parent and refinement fingerprints were exactly
equal there, including policy, move, tree, RNG and guard outputs. This is correct
below-cap behavior, exposing an invalid assumption in the gate. The recorded
failure remains a failure; no threshold was amended, no failed seed rerun, and
none of the eight conditional safety games launched.

## Separate real-deadline result

[Protocol](../benchmarks/plans/macos-misty-deep-refinement-deadline-2026-11-04-v1.json),
[runner](../benchmarks/misty_deep_refinement/deadline_probe.py).
Output: `results/macos-misty-deep-refinement-deadline-2026-11-04-v1`.

Eight independently preregistered processes on four unused seeds tested ordinary
controller calls without an iteration override and injected expiry after a saved
64-iteration policy. All passed, with 777 source pins and peak RSS 499,761,152
bytes. The unchanged overlay's 47 files were rehashed separately.

| Natural-budget seed | Parent time / iterations | Combined time / iterations | Combined nodes |
| --- | --- | --- | ---: |
| 2015101 | 0.421 s / 320 | 4.980 s / 37,024 | 7,954 |
| 2015102 | 0.423 s / 384 | 4.980 s / 36,928 | 7,952 |

Both final moves remained `d7d5`. Current-snapshot legal policies were retained,
node limits held and the final independent king-risk scan completed. There were
no evaluator fallbacks, restarts, pending reads or kills. Both injected-deadline
pairs retained exactly the completed 64-iteration solution.

**The combined natural-budget runs did not complete every commit pass.** The
material check used 120–126 ms and completed; `_catastrophe_prune` then expired
after 2.7–8.6 ms and preserved its input move. The independent king scan completed
in about 0.5 ms. The declared deadline check permits an incomplete guard only
when it leaves its input unchanged. A passed check therefore establishes that
contract, not completion of all tactical safeguards or absence of forfeits in
games.

This reveals a concrete allocation problem: extra time mostly refined an already
frozen tree, while final checks competed for a 150 ms reserve. A future bounded
experiment should distinguish a larger useful search tree from additional
iterations on a fixed tree, with final-check cost charged to the same total
budget. It needs a fresh protocol and safety/strength evidence; the two repeated
opening decisions do not justify changing caps, reserves or defaults now.

## Evidence and next boundary

`results/misty-deep-refinement-review-2026-11-04/completion.json` verifies both
terminal process ledgers, all pins and the isolated overlay. The original
composition gate remains failed. The separate deadline gate authorizes no games
and does not provide Linux validation. No remote source was uploaded or changed.
The existing early-guard cohort is still running; fetched progress at 04:30:43
UTC was early 6/10, shield 2.5/10 and captor 5/10, zero failures, 30/72 strength
games complete. No candidate has been selected.
