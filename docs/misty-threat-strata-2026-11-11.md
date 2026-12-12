# Equal-inclusion threat-stratified roots

The development diagnostic and controller qualification passed, but the complete
Mac strength screen finished at **8.5/24** (5W/7D/12L). Its independent audit
passed with zero forfeits. The candidate did not advance and remains opt-in;
no Linux qualification, confirmation, default change or release followed.

## Completed screen and replay findings

The screen completed at 15:54 UTC November 11. The independent reviewer checked
all 24 games, 2,201 decisions and 197 source/runtime pins. Candidate/parent
emergency decisions were 10/0; the candidate's ten occurred in two losses.
Maximum sampler time was 4.219 ms, below its 50 ms allowance. This negative
strength result follows the earlier 59.85% risk-MSE improvement: that surrogate
gain did not translate to improved play against this parent.

All twelve losing terminal decisions were inspected. Ten still used search,
had a complete risk table, and assigned positive immediate king risk to the
chosen move. Only one had a recorded zero-risk alternative; it fell outside
the guard's existing 0.2 search-value band. The other two used empty-belief
emergency decisions. These are outcome-selected diagnostics, not a causal
comparison or evidence that a stricter risk rule would win.

- **83810007 White, input ply 58:** all 47 compatible worlds were enumerated,
  without truncation. The final guard recorded 7/47 king risk for f7-f8=Q and
  0/47 for Qd5-d1. Search values were +0.584 and -0.110 respectively, so the
  conservative guard did not override. Promotion exposed the actual king to
  the hidden queen on e1. The sampler did not activate at this endpoint because
  support was below 64. This example concerns valuation/risk tradeoffs, not
  loss of the main belief or a sampler timeout; Qd1 is not proved to win later.
- **83810007 Black:** capped support fell to one board at input ply 39 and
  emptied at 41. The last six decisions used emergency fallback, ending with
  a2-a1=B while the king was capturable. Stratification changes search roots;
  it cannot recover support discarded by the belief enumerator.
- **83810011 Black:** the last decisions searched a single exact board, with
  the sampler inactive. Kf6 and then Rc2-g2 led to a win when White played
  Kg6-g7. This win likewise does not identify a sampler benefit.

Evidence: `results/misty-threat-strata-screen-independent-review-2026-11-11-v1.json`
and `results/misty-threat-strata-screen-game-notes-2026-11-11-v1.json`.
The latter preserves every game's terminal telemetry, three selected private
replays, input hashes and separately labeled referee-truth audits. No bot or
counterfactual policy was run during that analysis.

## Hypothesis and distinction from earlier samplers

The search still receives 32 equally weighted worlds. A uniformly drawn proposal
of at most 256 worlds is scored for immediate king danger after each private legal
action. Worlds with similar danger signatures are sorted into 32 equal-sized
groups; one world is sampled uniformly from each group. Every retained world
keeps the same marginal inclusion probability, 32/N. There is no Stockfish
proposal scoring, importance weighting, main-belief pruning or larger search tree.

If scoring expires, partial scores are discarded and roots are drawn uniformly
from the **same proposal pool**. An independent new fallback pool could bias the
result when completion depends on the proposal. This incorporates the earlier
balanced-root V2 correction. Previous Stockfish-weighted and action-gap samplers
did not pass their utility gates; they remain negative results.

## Preregistered development result

The first twelve qualifying player streams in the first 24 closed A/B/AB games
were selected using only private telemetry: first decision at ply >=20, complete
untruncated support of 64–4096 worlds and a nonconstant private king-risk action.
Both colors and candidate/parent streams appear. Outcomes and referee truth did
not select contexts. These are correlated development cases, not independent
held-out strength data.

All twelve histories reconstructed from initial position using private
observations and recorded own moves. No cached search roots or full-board truth
were injected. Every support's full native risk table was computed outside the
sampler clock; sixteen seeded worlds per context were checked against the official
referee's legal moves, observation and royal-risk calculation.

Across 64 fresh paired draws per context (768 total):

- Mean per-context candidate/uniform risk-MSE ratio: **0.40150**, a 59.85% reduction.
- Eleven contexts improved; one tied. All twelve reconstructed without failure.
- All 768 stratifications completed; maximum sampler time **1.889 ms** against
  the declared 50 ms budget and 55 ms elapsed gate.
- Equal-inclusion, distinct-root and partial/zero-deadline fallback contracts
  passed. A separate audit regenerated proposals, partitions, draws and errors,
  verified 156 source/data pins, matched logged exact risk tables where available,
  and confirmed that logged search roots belonged to reconstructed support.

**Rare-threat detection is not uniformly better.** Some contexts missed more
nonzero-risk actions despite lower MSE. Uniform inclusion intentionally does not
guarantee representation of every rare world. There is no posterior calibration,
CFR-value, game-win or Linux-timing claim.

Protocol: `benchmarks/plans/local-misty-threat-strata-2026-11-11-v1.json`
(`6d9728805da494a6e72cf9ca3dc16361cb36d7ad06babccf615c5918d8945a1a`).
Evidence: `results/local-misty-threat-strata-2026-11-11-v1/gate.json` and
`results/misty-threat-strata-review-2026-11-11.json`.

## Actual-controller qualification

`benchmarks/misty_threat_strata/controller.py` adds
`Controller(threat_strata=True)` around the frozen combined-correctness
Idle Budget parent. The default remains false. The hook applies only to the
first root sample inside `choose_move`; other guard samples remain unchanged.
Only at most 256 native worlds are decoded, even for large beliefs. The sampler
keeps the original search RNG draw count and uses separate snapshot-keyed
proposal/selection streams. It reserves one second for search and never extends
the ordinary turn deadline.

The separately preregistered controller study passed **22 stages / 21 real
Stockfish decisions**: six private prefixes, parent/off/on comparisons,
first-checkpoint interruption and forced sampler timeout. Default-off fingerprints
matched exactly; both openings were unchanged when enabled. All four nonopening
cases activated the sampler. Current-root and endpoint checks, hook cleanup,
ordinary turn bounds and evaluator lifecycle checks passed. Maximum sampler time
was **1.587 ms**. One of four development moves changed; that is not evidence it
was better. Preparation completed private beliefs outside the decision clock,
so full-game belief scheduling and timing remain untested.

Protocol: `benchmarks/plans/local-misty-threat-strata-controller-2026-11-11-v1.json`
(`c12b50b2a2a70568e754fc8b6fc3c842d0d94b2813f67cdcc79941dda13d7f6e`).
Evidence: `results/local-misty-threat-strata-controller-2026-11-11-v1/gate.json`
and `results/misty-threat-strata-controller-review-2026-11-11.json` (160 pins).

## Full-wire local safety completed; fresh screen running

The separate preregistered Mac study
`benchmarks/plans/local-misty-threat-strata-safety-2026-11-11-v1.json`
(`cdd3b489fe7b6b7d4778e05b6167ca3d9adc822190eaba7e6372890e450d0d3c`)
started at 13:50 UTC. Both players use the same frozen Mac parent and native
module; the only candidate change is `--threat-strata`. The unused native
information-cost feature remains explicitly off. Both startup games passed.

The eight full safety games comprise four at 30+2 and four at 180+2, balanced by
color, with natural terminal rules and a 1,000-ply ceiling. All belief work occurs
inside the ordinary game clock. They run sequentially under the local compute
lock and 6 GiB process-tree limit. The gate requires zero either-side forfeits,
clean clocks/provenance/private-root audits, at least eight sampler activations,
and activation in both colors. Safety scores do not select the candidate.
Outputs are under `results/local-misty-threat-strata-safety-2026-11-11-v1`.

The independent terminal reviewer is
`benchmarks/misty_threat_strata/game_review.py`. Only after the completed safety
gate and review pass may a separate fresh 24-game Mac strength screen launch.
Mac results will remain separate from the Linux cohort. Linux qualification
must wait for the current remote worker to release source/compute ownership.
Do not insert this feature into the running A/B/AB cohort or combine it with
other new features initially.

Safety completed at 14:19 UTC with **3/8 points**, zero either-side forfeits and
284 completed sampler activations. The short-clock group scored 2/4 and the
normal-clock group 1/4. The independent reviewer passed all ten games (including
the two startup games), 850 decisions and 191 pinned inputs; maximum sampler
elapsed time was 4.066 ms. Twelve temporary emergency decisions occurred in one
short-clock loss. Safety qualification does not establish stronger play.
Evidence: `results/misty-threat-strata-safety-review-2026-11-11.json`.

The separate 24-game screen was registered and launched at 14:23 UTC:
`benchmarks/plans/local-misty-threat-strata-screen-2026-11-11-v1.json`,
SHA256 `e8e6ea0db5693558c29a1d94aad587dda48ed9cf869aa7ca7f5327467e9d73a4`.
It pins 197 inputs and uses fresh seeds 83810001–83810012 in both colors at
180+2. The candidate is unchanged from safety. Twelve accounting controls
passed, including incomplete-schedule, score, duplicate-game and either-side
forfeit rejection; evidence is
`results/misty-threat-strata-screen-admission-2026-11-11-v2.json`.
Supervisor 66941 and runner 66944 were verified live; both first-game identities
match the declared Python/native files. Advancement still requires at least
15/24 and a clean independent audit. No automatic confirmation or promotion.

### What three safety replays do and do not show

- **83711004 Black:** all 60 decisions searched, and the final belief was exact
  with 429 boards. Its king escape had the lowest measured immediate danger,
  35/429, but the actual board was dangerous. Earlier, at input ply 89, the final
  king guard replaced Kg6-h5 (danger in all 114 boards) with Rb1-h1 (zero measured
  king danger); Kg2xh1 then took the rook. This is a useful guard/value interaction
  to inspect, not evidence that the rejected move was better.
- The same game's apparent queen blunder at plies 46–49 was **a balanced
  exchange**: QxN, QxQ, BxQ, RxB. Each side lost a queen and minor piece. The
  five-board exact belief and inactive sampler rule out sampling variance at
  that decision, but the exchange itself is not a material error.
- **83711004 White:** Qa6-a8 was followed by Kb8xa8, losing the queen, yet White
  won: the black king then lay on Ra1's open file. Material loss alone would
  mislabel this successful trap. **83711003 Black** instead ended with an
  unfinished, capped belief and nonzero measured risk for every legal move;
  none of its 65 decisions used emergency fallback.

These are post-decision interpretations, not alternative-policy experiments.
Raw replays, private telemetry hashes and selected decisions are preserved in
`results/misty-threat-strata-safety-game-notes-2026-11-11.json`.
