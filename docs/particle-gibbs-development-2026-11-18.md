# Rejuvenating complete hidden histories

The retained-history and proof-sharing studies left narrow collections even when
their mechanics passed. This experiment changes earlier hidden moves rather than
copying only the surviving endpoints. It is a new isolated inference component;
the current Fogitos release and every playing default remain unchanged.

The reference is [Particle Gibbs with ancestor sampling](https://jmlr.org/papers/v15/lindsten14a.html),
particularly the Metropolis-within-Gibbs ancestor update and action/innovation
representation in section 6. The adaptation uses complete action histories.
Its explicit target is uniform hidden legal opponent moves conditioned on every
received observation. Recorded own moves are interventions. This target is not
an accurate opponent policy merely because the sampler preserves it.

Ordinary conditional particle filtering fixes a reference ancestor. The candidate
proposes a different prefix from the particle weights. It replays the entire
remaining reference action suffix, checking observations, legality, repetition
and terminal conditions. Its Metropolis acceptance uses the suffix-likelihood
ratio; the ancestor proposal weights cancel. There is no truncated lookahead or
uncorrected heuristic pruning. Each completed sweep selects one complete history.
Internal conditional particles are not exported as independent posterior samples.

The component pauses at bounded operations and retains unfinished sweep progress.
Only a completed endpoint can replace the valid reference. This study has a fixed
observation endpoint; it does not implement online insertion of new observations
or recovery without any valid reference. A future playing integration must
revalidate every carried path and qualify that interface separately.

Before real-history comparison, exact finite transition matrices must preserve
their target distribution to 1e-10, including a non-Markov and zero-support case.
A deliberately truncated ancestor likelihood must fail stationarity by more than
0.001. Independent Python chess replay checks both private streams, own moves,
terminal conditions, en passant, castling, promotion, log target and path identity.
One-operation interruption must match uninterrupted computation exactly.

Development uses all 16 eligible ply-16/24 queries from the completed native
history study: eligibility is an already complete nonempty private-only sample,
without selecting outcomes or accuracy. Eight other queries lack a valid
reference and remain excluded explicitly. These are consumed development games,
not a holdout or an empty-belief recovery test. One weighted sampled reference is
locked per query before execution. Four chains per arm start from that same path.
Each chain gets three seconds, 16 particles, 50 ms scheduling slices, and a
512-position board-rules cache. Both arms use the same seeds and lane, with
alternating execution order. Up to 16 disjoint CPU lanes run under one compute
lock, capped at 4 GiB per worker. GPUs do not accelerate this implementation.

Every selected output is archived, including repeated states. Prediction averages
completed states equally within each chain and chains equally. If no sweep
finishes, the preexisting reference is retained and the completion gate fails.
No convergence, independence or unbiased deadline-limited sampling is claimed.
All private outputs are sealed before a separate process reads referee truth.

The registered development gate requires clean mechanics, replay, memory and
clock audits; at least one complete sweep in every chain; earlier hidden actions
changed in at least eight cases; mean distinct endpoint coverage at least 1.25
times ordinary Particle Gibbs; no worse hidden-square Brier than that control;
and at least 5% improvement versus the initial single-path prediction. These are
engineering advancement criteria, not statistical proof of playing strength.
The archived 64-path population is also reported descriptively.

An integrity/infrastructure failure stops the study without retry. A failed
usefulness gate closes this design without games. A pass warrants a separately
registered fresh sequential-history test and online integration; it does not
launch strength games automatically. The source, library, inputs and all results
are pinned by the execution protocol. Frozen v5 remains the submission choice.
