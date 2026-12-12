# Private tactical certificates on a frozen neural policy

The 768-game local pilot completed and passed its preregistered exploratory
performance gate. The candidate scored **143/256 (55.86%)** against the same
network without the certificate filter. The paired 95% interval is
**49.41–62.30%**, so this is a promising diagnostic, not confirmed superiority.
There were no game execution failures. No default or arena submission changed.

## What changed

The frozen recurrent PPO model still supplies move preferences and its value
estimate. A separate exact module checks each proposed move using only the
current private observation and privately reconstructed legal actions. It
certifies an immediate king loss only when a visible enemy piece attacks the
post-move king and every necessary sliding-ray square is known empty.
Unknown squares never count as empty. Promotions, en passant, captures and
castling update the known cells before checking attacks.

The candidate removes certified losing moves if any uncertified action remains,
then renormalizes the unchanged neural preferences. If all legal moves are
certified, it keeps the original policy. This last case did not occur in the
pilot. Absence of a certificate does not establish safety: hidden attackers can
still win. This is a deterministic tactical component, not learned hidden-state
prediction or a multi-ply search. Its adapter is opt-in and disabled by default.

The preliminary development audit examined 191,920 actions in 6,730 decisions
from 384 already inspected games. Every reported attacker was verified afterward
against the referee; there were zero false certificates. Those old games were
development evidence only. The 768-game pilot used new seeds and unchanged
weights, with no training.

## Complete pilot results

| Comparison | Points | Interpretation |
| --- | ---: | --- |
| Certificate policy vs identical unfiltered model | 143/256 | Primary exploratory comparison; interval includes 50% |
| Unfiltered model vs earlier warm start | 63/128 | Independent fresh opponent check |
| Certificate policy vs earlier warm start | 102/128 | Positive diagnostic; different seeds from the preceding row |
| Unfiltered vs uniform legal moves | 61/64 | Rules opponent |
| Certificate policy vs uniform legal moves | 62/64 | Same allocated rule seeds/colors |
| Unfiltered vs capture-first rules | 48/64 | Rules opponent |
| Certificate policy vs capture-first rules | 51/64 | Same allocated rule seeds/colors |

The registered gate required at least 55% head-to-head, at least 50% against the
warm start and no rules-opponent regression exceeding five percentage points.
All 768 games completed before that gate was calculated. Games were unclocked
local CPU diagnostics, not Linux timed strength games. The 102/128 result must
not be interpreted as 39 games saved relative to 63/128: the two warm-start
comparisons used independent game seeds and can produce different trajectories.
The unfiltered model's earlier 87/128 warm-start result also varied substantially
from this fresh sample; retain both instead of selecting the favorable estimate.

## What the games show

In seed **81810385**, White could see a black queen on f2 attacking its king on
e1. The certificate removed 26 immediately losing choices and retained only
`Kxf2` and `Nxf2`; the actor selected `Nxf2` and eventually won. This shows the
intended mechanism, not proof that the unfiltered policy would have lost that
particular game.

Against the earlier warm model, the unfiltered policy had 17 terminal losses
with a privately certified threat. The filtered policy had zero such losses in
its separate sample. It still lost 25 games: 19 to never-seen hidden attackers,
four to hidden attackers seen earlier and two to visible attackers whose attack
ray included unknown cells.

All 110 terminal losses in the primary head-to-head comparison involved hidden
attackers: 62 previously seen and 48 never seen. For example, in **81810002**,
Black had just seen White's queen on e2. It disappeared, moved to e5, and
attacked the king on e8; Black played `Bh6-e3` and lost. The hidden move and
piece identity are referee-only explanations after the decision, not actor
inputs. The filter cannot certify that threat from the current observation.

In **81810443**, White saw a bishop on h4 but could not see every square between
it and e1. The conservative certificate correctly declined to assume an empty
ray. White chose `Nf3-e5` instead of the available bishop capture and lost.
These examples motivate future uncertainty-aware search or history learning;
they do not justify silently relaxing this exact filter into a guessed guard.

## Verification and preserved failures

Nine certificate contracts and six policy-adapter contracts passed. The first
adapter fixture accidentally put a knight on a non-attacking square; its failed
log is retained, and only that fixture was corrected before registration.

The independent final audit verified all 22 protocol input hashes, replayed
16,474 candidate decisions and both players' original-batch choices, checked
the canonical mask against physical-coordinate private certificates, and found
zero false certificates. The audit itself initially required identical sampled
moves under singleton inference. One choice differed because a random draw
fell within a roughly 9.1e-8 shift in cumulative probability caused by inference
batching. A separate original-batch replay reproduced every recorded move
exactly. Maximum singleton probability drift over the cohort was 7.30e-6.
The failed auditor/source/log are preserved; no game or checkpoint was rerun,
changed or removed.

A passive forensic script initially used standard-chess legal moves, which
exclude some legal Fog of War moves. That analysis failed with a missing action.
Its source and log were preserved, and the analysis was corrected to reconstruct
the actual private observation stream. This did not affect either the playing
policy or the already completed independent game audit.

## Next step and evidence

Update: the separate adapter qualification completed all eight full games,
with zero failures and every decision independently reproduced. A subsequent
Mac historical-Misty screen encountered truncated diagnostic retention after
one preserved loss. The capture-only repair passed its contracts, and the new
24-game screen finished **0/24** with fresh seeds and unchanged bots. Its full
independent audit passed, but the strength gate failed. See the
[historical comparison and failure accounting](selfplay-historical-screen-2026-11-11.md).

The result permits separate clocked adapter qualification and an independently
registered historical-opponent comparison. It does not replace the current
four-arm Sketch5 training cohort or its fixed evaluation. A separately registered
24-game Linux comparison of the **unfiltered** frozen neural checkpoint against
Fogitos v5 remains prepared but undispatched; do not substitute this candidate
without a new protocol. Historical Misty issue variants remain an alternative
research route, and no architecture is assumed to succeed.

- [Pilot protocol](../benchmarks/plans/local-selfplay-certified-policy-2026-11-11-v1.json)
- [Complete gate and scores](../results/local-selfplay-certified-policy-2026-11-11-v1/gate.json)
- [Independent terminal review](../results/selfplay-certified-policy-terminal-review-v2-2026-11-11.json)
- [Private-history loss and win analysis](../results/selfplay-certified-policy-loss-analysis-v2-2026-11-11.json)
- [Development certificate audit](../results/local-selfplay-private-tactics-2026-11-11-v1/report.json)
- [Prepared Linux historical screen](../benchmarks/plans/sketch5-selfplay-frozen-release-screen-2026-11-11-v3.json)
