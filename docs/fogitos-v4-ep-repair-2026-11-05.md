# Fogitos en-passant serialization repair

The v3 Czechmate forfeit was an uncaught information-set consistency exception.
The released search-root serializer used ordinary `board.fen()`, which can omit
an en-passant right under an orthodox pin. Fog chess permits that capture.
Observation-equivalent roots could consequently expose different action sets.
Both-color synthetic reproductions triggered the exact arena exception; the
actual arena's sampled roots and RNG state were not logged.

`benchmarks/misty_fog_rules/repair.py` installs `board.fen(en_passant='xfen')` at
this boundary. Seven maintained configure routes and the original bridge now
install the common rule. The deadline controller additionally catches only the
specific `inconsistent owner/actions in information set N` ValueError, logs it,
discards the invalid tree/checkpoint, retains private belief/history, and returns
a current legal emergency action. Other errors continue to surface. This
containment is not an improved fallback strategy.

Frozen historical sources, native libraries, scored runs and ZIPs remain intact.
Seven old Mac source copies were identified as affected; their maintained launch
paths receive the fix. Directly rerunning an old frozen package still reproduces
old behavior. The C++ Obscuro/Adaptive paths do not use this Python search-root
serialization boundary and were not patched speculatively.

The corrected **`dist/fogitos-v4.zip`** has SHA-256
`c6ea3f31d712626d825963eb51cd5192c038769ce0aaaca3ccd384f7f07ef340`.
Its parent v3 SHA is
`10e37f77963deda2309aa0220781aac594d98c3e9b221c6bd2c1a3d662b0e7ff`.
The native binary and algorithm flags are unchanged.

Validation passed:

- Both-color hidden-pin EP cases preserve private observations and legal actions.
- Actual controllers survive injected known failures, retain belief, and play
  normally on the following turn; unrelated errors are not swallowed.
- Maintained collection audit passes, including the batched route.
- Linux package: 12 bootstrap cases and two fresh fixed-work old/new policy
  parity cases pass.
- Two complete Linux 180+2 deployment games against the official baseline pass,
  both wins and no failures. These are deployment checks, not strength evidence.

Evidence: `results/sketch5-fogitos-ep-repair-2026-11-05-v1/gate.json`,
`results/macos-fogitos-ep-repair-2026-11-05-v1-checks.json`, and
`results/macos-fogitos-ep-repair-collection-2026-11-05.json`.

A separate `dist/misty-v2-ep-repaired.zip` was structurally exported for the
collection, with recorded hashes; it has not received v4's Linux deployment
validation. Prefer the validated v4 package for a release.

**Status: packaged and locally/Linux validated, not uploaded or arena validated.**
The later [150-game survey](arena-v3-survey-2026-11-05.md) identifies emergency
policy, observability and search-terminal issues that this narrow EP repair does
not fix. They require separate patches and evidence.
