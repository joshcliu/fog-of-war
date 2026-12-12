# Joint private-belief value diagnostic

Design fixed before V2 corpus completion or any model fit. This is a new
representation experiment, not a playing-strength claim. The earlier archival
history model failed; its holdouts are excluded here. No parameter search or
automatic integration follows this study.

## Question and four fixed arms

Can relationships within possible boards predict the eventual outcome better
than calibrated search scores, remembered observations, or average piece
locations? For example, a hidden queen and an exposed king can co-occur in some
worlds even when their marginal square frequencies look harmless.

All four arms receive the same 32 private scalar features: raw current search
value and its missingness, clock, ply, retained population, side, observed piece
counts, recorded opponent-policy identity, enumeration status, sampled/root
counts, policy entropy and maximum mass, own legal castling and legal count.
Opponent identity is research metadata for conditioning on the recorded policy;
it is not supplied to the frozen actor and does not qualify an unknown-opponent
arena model.

1. **Calibration:** one linear logit from those scalars.
2. **History:** scalars plus a small CNN of the current private observation,
   last-seen square contents and age since last visible. Memory is a summary,
   not a claim to represent the full information set.
3. **Marginal:** history plus a nonlinear encoding of the average of up to256
   independently sampled compatible boards.
4. **Joint:** the same parameters as marginal, but apply the nonlinear encoder
   to each board first, then aggregate mean, variance and maximum. This retains
   some within-world correlations while being invariant to sample order.

World features contain actor-relative pieces, castling rights, en-passant square
and halfmove count. Missing beliefs have an explicit empty mask; no plausible
board is invented. The uniform sample is from the retained enumeration, not a
calibrated posterior. No referee board, actual opponent moves, selected own move,
seed, game ID, ledger digest or outcome enters a feature encoder. The raw root
policy contributes only entropy and maximum probability, equally to every arm.

## Data and leakage controls

Require the complete, independently audited
`sketch5-belief-value-corpus-2026-11-12-v2` first. Its384parents, frozen actors,
180+2 clocks, seeds and nominal120/36/36 family splits are unchanged. Freeze
every consumed raw file and the completed corpus review in an input manifest
before dispatch. Never fit from a partially fetched corpus.

Union color-pair families sharing an identical first24physical moves or an
identical full trajectory, using moves only for grouping. Cross-split unions
move wholly into training; all actor sides, turns and later descendants share
the resulting group. Require at least80/24/24 groups with eligible records.
Read both logged v5 perspectives in self-play and the v5 perspective against
each native opponent. Use actual private observations through each decision;
retain decisions at plies4 through200 inclusive, including explicit missing
search/belief cases. Censored games contribute no labels and are reported.

Targets are actor-perspective final points under the recorded frozen policies.
They are not minimax values, per-world outcomes or counterfactual frontier
targets. Each family receives equal weight; within it each physical game,
then each logged actor perspective, then each eligible turn receives equal
weight. Long games and two-perspective self-play must not dominate.

Training, validation and test exports are separate. Fitting opens only train
and validation. Test predictions are made once, after all eight fits finish
and their chosen checkpoints are frozen. No changes after looking at labels.

## Fixed training and gates

Four arms, each with seeds92510001 and92510002. Forty epochs, batch128, AdamW
weight decay.01, learning rate.02 for calibration and.001 otherwise, gradient
norm clip1. Use weighted binary cross-entropy, including target.5 for natural
draws. Select the earliest checkpoint with minimum validation family Brier.
No seed selection or hyperparameter sweep. Save all320checkpoints and hashes.

Model contract seed92530001: private feature allowlist and color canonicalization,
past-only memory, padding and permutation invariance, finite empty-belief
gradients, equal marginal/joint parameter counts, and a controlled co-occurrence
example distinguishable by joint but not marginal. Independently reconstruct
exports from sealed private wire inputs before fitting, and check the saved
predictions and selection arithmetic afterward.

The joint arm must improve test family Brier by at least5% relative to **each**
of calibration, history and marginal, in **both** seeds. For each comparison,
the paired95% bootstrap interval's lower bound on absolute Brier improvement
must exceed0 (10,000 resamples, seed92520001). Require no absolute Brier
regression above.02 in any nonempty opponent-policy, side, or private decision
phase subgroup (plies4–39,40–79,80–200). Report subgroup group counts and
uncertainty; small cells do not establish broad generalization.

Latency gate for each joint seed: one CPU thread, end-to-end encoding of a
single private summary plus up to256sampled FENs and inference, p95<=50ms.
Choose the32test records with greatest sample count, ties by ID, without using
their labels. Warm up each once, then measure10rounds in fixed order. Also
report cached batch32 model-only latency for context; it cannot replace the
end-to-end gate. This qualifies root use only, not thousands of leaf calls.

## Resources, stopping and interpretation

Sketch5 only, under one source/compute owner, after the corpus releases its
locks. Up to two currently unused GPUs, one fit per GPU, with disjoint two-core
CPU lanes. If none is free, use up to two CPU lanes with one Torch thread each.
Record GPU UUIDs, versions, affinity, load, runtime and peak memory. Do not touch
other users' jobs. GPU memory limit32GiB per worker, host RSS24GiB per worker;
CUDA workers do not inherit a small virtual-address-space limit. Per-fit
watchdog1800s; full job budget4hours. Contracts/export and final CPU evaluation
also run under the parent compute lock. Environment is the already qualified
`.venv-attacker-v1/bin/python`; preserve its lexical virtualenv path.

The existing dispatcher's historical CPU profile hard-limits virtual address
space to8GiB, which is incompatible with CUDA. Preserve that pinned launcher.
Use the separate `scripts/remote_learning.py --plan ...` entry, sharing the
same authenticated socket and source lock, with the versioned
`scripts/learning/remote_worker.py`. Its outer watchdog limits aggregate RSS
to64GiB and runtime to4hours, and cleans up only its owned descendants. Upload,
status and fetch still use `scripts/remote_compute.py`. This changes no host
settings or historical job. Never dispatch it while the corpus is active.

Any integrity, provenance, nonfinite training, allocation or worker failure
stops further admissions and drains active workers. Preserve attempts; no
replacement seeds. A failed prediction or latency gate is a completed negative
result, not permission to tune on test data. Even a pass only motivates a new
private-history-consistent branch/frontier study. It does not launch games,
change a default, upload to the arena or establish top-five strength.
