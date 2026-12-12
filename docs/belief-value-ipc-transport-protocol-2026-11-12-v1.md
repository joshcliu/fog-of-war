# Parent-owned telemetry transport: engineering qualification

The fresh144game held-out collection completed naturally with zero forfeits,
but one v5 process lost its entire60record private buffer at teardown. Its
metrics recorded587,133buffered bytes. The referee spent about5.52seconds on
that side's cleanup, consistent with its5.5second forced-shutdown deadline.
The wrapper persisted only after the original engine cleanup returned. We
cannot identify the exact blocking frame from these logs. All9,121available
records passed independent checks; the cohort and model admission remain failed.
No missing records are invented and no affected game is silently replaced.

The bounded repair hypothesis is to move persistence ownership to the match
supervisor. The actor retains the exact private capture, separate sampling RNG,
serialization and hashing, then sends each complete record over a private local
Unix socket before returning its action. The parent drains opaque records to
an exclusive file; it does no search or decisions. Completed records survive
actor SIGTERM/SIGKILL and blocked engine cleanup. This changes collection
instrumentation only, not any frozen bot or arena submission.

Limits:16MiB total per actor,256KiB per record,40ms socket-write timeout after
startup connection,5.5second parent drain timeout. Corrupt/truncated records,
overflow, transport/write errors or missing metrics correspondence fail; never
skip records. Capture/encoding/socket-send remain on the game clock. Parent
disk persistence is separate collection work, not extra bot search time.

First qualify deterministic transport contracts under a compute slot: ordered
exact bytes; complete records preserved after abrupt actor SIGKILL; prior
records retained but incomplete trailing record rejected; malformed JSON,
oversized records and total-byte overflow rejected; actor-side bounds checked;
blocked actor cleanup cannot retain the socket or prevent parent drain once the
referee kills that owned actor. Preserve all negative-control artifacts.
These synthetic checks are not actor parity, game strength or a dataset gate.

Only after these contracts pass, separately register Linux frozen-actor
qualification with fresh seeds: eight fixed-work logging-off/on comparisons,
then24short integrations across the three frozen opponents. Require unchanged
raw search, actions, beliefs and RNG; exact private/replay/clock/provenance checks;
zero forfeits; all captured records persisted; original50ms on-turn logging
gate. Linux must repeat the transport contracts. Freeze source/runner/plan
hashes before testing. Any failure stops admissions and requires review; no
trace rerolls. No full corpus, model fit or games launch from this foundation
step. Fresh held-out data and a new model data protocol are required after
qualification; neither the failed cohort nor model V2 is reclassified as passing.
