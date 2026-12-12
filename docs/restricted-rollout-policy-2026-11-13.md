# A private rollout policy without reconstructed opponent memory

Registered November 13, 2026. Protocol:
`benchmarks/plans/sketch5-rollout-policy-2026-11-13-v2.json`.
This is a separate component experiment; no playing bot is changed.

V1 was rejected by the upload allowlist before any transfer, worker or test:
the manifest included the frozen release ZIP. V2 keeps that release identity
as metadata, removes it from upload inputs and reserves new seeds. The original
protocol and upload failure remain recorded. V2 supervisor 2980687 completed
at 00:08 UTC November 14 and was verified absent at 00:08:19. All four fits
completed; both scientific gates failed. Independent review passed.

## Research rationale

[Learned Belief Search](https://arxiv.org/html/2106.09086v1) explains why
history-dependent policies need valid hypothetical private histories during
rollouts. Its public/private factorization is especially convenient for Hanabi;
Fog of War does not generally have that shortcut. Our full-history sampler has
not reconstructed late positions within its practical budget, even after exact
native acceleration. Continuing to make that an absolute prerequisite would
block testing whether private-information continuations improve our decisions.

The proposed simplification is ours: deliberately train a policy whose inputs
are only its current private observation, legal moves, own castling rights,
privately available en-passant information and public ply count. It omits clock,
last own move, stale sightings and recurrent memory. Such a policy can act from
a sampled board's generated private view and rule metadata. It does not need
an invented recurrent state. This restricts the policy class; it does not make
the underlying game Markov, recover missing belief support, or model a strong
opponent's actual memory.

Removing policy memory does not remove simulator history requirements. A
sampled board must still have valid rights, counters and repetition information
for exact continuation rules. Before any rollout study, audit which of these
Misty actually preserves; missing repetition history must not be silently
treated as a fresh game. This policy experiment resolves only the actor-input
interface, not that separate rule-state question.

## Matched comparison

- 192 training, 32 validation and 32 test game families from the audited
  both-top-20 cache; both player perspectives teach the same canonical policy.
- Related complete trajectories, common 24-ply prefixes and nearby versioned
  matchups stay together. Earlier public-policy teacher games and history-study
  selections exclude their entire related families. Other historical archive
  analysis is not claimed to be unseen. Selection ignores outcomes, requires
  at least 16 plies and caps each versioned matchup at eight selected families.
- Current control: the existing compact architecture uses current observation,
  previous own move, clock and rule metadata; it has no recurrent memory.
- Restricted candidate: identical parameterization, training and initialization
  seeds; last-move/clock channels are zero in both training and inference.
- Two seeds per arm, four simultaneous GPU fits, 40 fixed epochs. Only validation
  loss selects checkpoints; test inference occurs after all four are locked.

The private export is audited against referee truth only afterward. Redacting
the true board, opposing private observations, hidden opponent actions and
outcomes must leave actor inputs unchanged. Strict schema, ignored-field,
action-permutation, gradient and special-rule checks precede training.

## What would justify the next step

For both seeds, overall and after ply 24, the paired 95% upper bound on extra
prediction loss must be at most 3% of control loss, with top-three agreement no
more than two percentage points below control. We also retain the previous
absolute competence hurdle: at least 60% top-three agreement and 20% lower loss
than uniform legal play. CPU p95 including feature encoding must be at most
10ms for one position and 50ms for 32. A weak control does not admit a weak
candidate merely by matching it.

Passing would justify a separately registered private-rollout diagnostic, not
a submission. The next comparison would hold root hypotheses and candidate
actions fixed, use private actors during continuations, and train endpoint
values for those same continuation policies. [Ataraxos](https://arxiv.org/html/2511.07312v2)
motivates this policy/belief/value consistency. An imitation model by itself is
neither a calibrated opponent posterior nor a counterfactual value function.

Any resulting playing candidate still needs safety games, the complete balanced
24-game screen, fresh confirmation and old-bot population checks. Frozen
submission and defaults remain unchanged.

## Completed result

The export contained 18,858 training, 3,338 validation and 3,076 test decisions
from 192/32/32 separate families. All private export, negative controls and
model contracts passed. Four 40,937-parameter models trained concurrently on
four GPUs; the complete remote study took 119 seconds and peaked at 15.34 GB
aggregate RSS. This is supervised expert-action imitation, not RL self-play.

| Metric | Current, seed 1 / 2 | Restricted, seed 1 / 2 |
| --- | --- | --- |
| Held-out action negative log likelihood (lower better) | 2.468 / 2.464 | 2.519 / 2.523 |
| Overall top-three expert-action agreement | 53.10% / 51.87% | 50.98% / 50.27% |
| After ply 24, top-three agreement | 48.53% / 46.83% | 45.49% / 44.23% |
| CPU p95 single position, including encoding | 0.959 / 0.957 ms | 0.969 / 0.963 ms |
| CPU p95 batch of 32, including encoding | 16.70 / 16.69 ms | 16.72 / 16.76 ms |

Both restricted seeds failed noninferiority and absolute competence. After
the opening, their NLL deficits had paired 95% intervals [0.035,0.103] and
[0.036,0.114]. Latency passed. No rollout, safety or strength games launched;
no candidate or favorable seed was selected.

The independent V2 review passed 3,798 source/input pins, 861 artifact pins,
25,272 exported rows, 160 checkpoints and 64 repeated forward predictions.
V1 reviewer-only portability check stopped at a 2.0266e-6 Mac/Linux probability
difference, just above its 2e-6 tolerance. A separate diagnostic found zero
argmax changes and maximum row-L1 difference 5.77e-6. V2 explicitly checks
1e-5 absolute/1e-4 row-L1 bounds and identical argmax. All scientific gates,
models and saved predictions are unchanged; nothing was fitted or rerolled.
The failed review/source and numerical diagnostic remain preserved.

## Mechanism and next actionable design

Post-hoc private examples show why recent actions may matter. In game
`ygeqgsrx`, Black ply 41, the previous own move was Nf6-e4. Both controls
preferred the recorded bishop capture b7-e4; both restricted policies preferred c5-d4.
In `xh3rp7bb`, White ply 30, the previous own move was Nf4-d5; both controls
preferred the recorded queen capture b3-d5, while both restricted policies preferred e3-e4.
These are expert-prediction disagreements, not demonstrated better counterfactual
outcomes. The intervention removed last move and clock together, so their
individual contributions remain unresolved. See the sealed
`results/rollout-policy-posthoc-examples-20261113-v2.json` record.

A useful next design is to keep one explicit last-own-action field while
removing only the clock. At our decision, a simulated opponent needs its most
recent hidden move only for its first reply; later rollout actions update this
field normally. Retaining that transition label alongside a belief world may
be much cheaper than reconstructing a complete private history.

Static inspection of the frozen upstream archive (`fow_rust/src/lib.rs`,
PackedPos at lines 150–157 and opponent update at 1268–1296) confirms that the
base stores placement, rights, move counters and EP, but not the action that
produced the world. A future implementation would need to preserve that label
through expansion and deduplication; different last actions reaching the same
board cannot be arbitrarily collapsed for this policy. It also needs a
documented weighting target and the repetition-state audit noted above.
This is a new, unregistered design, not an implemented successor or a claim
that stronger imitation alone yields a stronger bot. The earlier failed
competence threshold remains failed.

Evidence: `results/sketch5-rollout-policy-2026-11-13-v2/gate.json`,
`results/local-rollout-policy-review-2026-11-13-v2/review.json`.
