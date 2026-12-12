# Let completed search choose the move

Anytime Growth RC2 finished at 12.5/24 against frozen v5 and 13/24 against its
fixed-tree control. Its deadline checks worked, but neither strength cell passed.
In one recorded loss, the completed solver chose Qh5xd1, removing a rook and
threatening the opposing king. A later material heuristic replaced it with
Nf5xg3. The opponent's two-rook attack then left no king escape. That sequence
was present in six of the twelve private roots, including the real board. This
is a posthoc mechanism example, not a strength estimate.

The next candidate keeps the same 128 roots, growing tree, leaf evaluator,
belief maintenance, clock formula and publication reserve. The experimental
`ENABLE_NATIVE_POLICY_COMMIT` flag extends the existing early checked-policy
path to the final move. It retains policy extraction, legal masking, immediate
king capture, the independent king-risk check and deadline recovery. It bypasses
the optional final material and catastrophe substitutions. Logging labels the
result `king_checked_policy`; it does not claim a completed material scan.
The runtime flag defaults off; only the separate research package enables it.

The competing explanation is that shallow guards compensate for missing search
branches or inaccurate values. Removing them could increase material losses.
Earlier monotonic-guard and material-exchange studies did not establish general
strength. Therefore neither the one trap nor the candidate's simpler readout is
sufficient for selection.

Before games, the registered Linux qualification checks four predetermined
early private histories with balanced colors. At 64 fixed passes, the original
and patched-disabled versions must agree on moves, roots, values, tree sizes,
king counts and commit/guard outputs. The enabled version is checked at fixed
work and at the normal clock; optional-guard calls are made fatal so accidental
execution cannot silently pass. Three actual-controller interruptions exercise
expansion, whole-turn expiry and a later interrupted publication. The existing
immutable-checkpoint contracts and standalone launch checks also must pass.
These are component tests, not playing-strength evidence. No failed case is
rerun silently. The final game protocol will pin the resulting archive.

The intended game comparison is eight new short-clock safety games, then two
complete 24-game balanced-color cells at 180+2 against RC2 and frozen v5. Both
must earn at least 15 points with zero forfeits and clean clocks/provenance to
advance. Parallel games use up to 24 disjoint four-logical-CPU lanes, four
startup slots, an 8 GiB process limit and a 100 GiB aggregate limit. A successful
screen does not promote a default or authorize uploading a bot.

Qualification protocol:
`benchmarks/plans/sketch5-native-policy-qualify-2026-11-17-v1.json`.
