# Proof sharing with retained histories: registered comparison

The qualified contradiction sampler and completed-history bank are now composed
in an isolated native library. Frozen v5 is unchanged. This is an inference
comparison; it does not change search roots or play counterfactual games.

Both arms retain completed hypotheses and resume partial conditioning. They use
the same frozen model, exact updater and total clock allowance. One arm also
remembers exact proofs that a hidden continuation cannot match the received
observations. The fixed allocation is 45% exact update, 45% carrying hypotheses
then drawing new proposals, and 10% readout reserve. Rejected trials remain in
the importance-weight denominator. Stale results and delayed source deletions
must be revalidated after new observations.

The initial metadata roster contained 48 historical frozen-v5 games against
Auxiliary Recovery and Misty Opening. Two Auxiliary color-paired families had
an already-consumed move transcript, so both complete pairs were excluded before
any forecast. The remaining roster has 44 private histories, 22 as each color,
and 22 paired families. Every eligible history is retained regardless of score.
These are archived development games fresh to this inference comparison, not
new tournament games or an independent final strength holdout.

The runner first qualifies the combined library against both frozen component
binaries, the default-off parent and independent Python rules. It also tests
actual shared-parent interaction, interruption parity, the two-source weight
counterexample and delayed deletions. Only after this gate does it run all 88
matched filters. It then seals their outputs and runs 44 independent paired
audits before aggregation. Up to 24 disjoint four-logical-CPU lanes are available
under one compute lock, with 4 GiB per child and a 96 GiB planned aggregate cap.
There is an actual 90-minute process-group watchdog.

Usefulness requires at least 90% current and 75% supported coverage on native-live
queries, at least 50% supported late coverage, and a ten-percentage-point support
gain over the retained-history control. A supported sampled bank must be current
and have ESS at least eight; the exact alternative uses the prior 0.10 unresolved
fraction threshold. Missing forecasts retain their original penalties. Prediction
must improve against native roots with a positive family-paired confidence lower
bound, satisfy the king/action-risk safeguards, and not regress against the
retained-history control. Faster rejection alone is insufficient.

Every saved weight, lineage and certificate is audited. Selected complete paths
are replayed using independent Python rules at every turn. At late-game scale the
audit is conditional on recorded source-partition metadata; it does not enumerate
the entire posterior. Fixed-trial mechanics do not imply unbiased estimates under
deadline stopping, and empirical ESS is not a guarantee that the actual board is
represented. These limits remain explicit when interpreting any result.

## Execution record

V1 stopped in its initial manifest check, before creating its result directory,
compiling or evaluating any validation input. An old independent game audit was
present locally but absent on Sketch5. Its supervisor, log and source archive are
preserved in `results/local-proof-retention-dispatch-failure-2026-11-18-v1.json`.

V2 supplies byte-identical copies of the two historical audit documents as
explicit local inputs. The candidate, clocks, gates and unplayed roster are
unchanged; diagnostic, sampling and bootstrap seeds are fresh. Its protocol is
`benchmarks/plans/sketch5-proof-retention-histories-2026-11-18-v2.json` and runner
is `benchmarks/proof_retention/study.py`. Consult coordinator
`proofRetention20261118` and the live remote job before any action. Do not duplicate
the job, overwrite partial evidence or modify owned source while it runs.

No automatic strength games, default change or arena upload follows this study.
A full pass permits a separately registered playing integration; a failure must
be explained from the preserved evidence.

V2 was dispatched after the terminal upload receipt and a fresh no-live-worker
check. Supervisor 3927774 acquired the compute slot; composition qualification
is the first stage. The receipt is recorded in the coordinator.

V2 completed at06:34:31UTC with all88filters and44paired audits. Correctness,
clock andmemory checks passed; coverage/prediction gates failed. See
[the complete results and cases](proof-retention-history-results-2026-11-18.md).
Source/compute ownership is released; no strengthgames ordefaultchange.
