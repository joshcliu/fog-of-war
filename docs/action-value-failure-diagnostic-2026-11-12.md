# Failed source episode: private-stream diagnosis

The registered action-value corpus stopped after 562 source attempts: 561 clean,
one failure, and 206 unstarted sources. No paired continuations or fits launched.
Supervisor 2623668 was absent at 13:32 UTC; the terminal record marks the study
failed with unchanged provenance. Preserve it without resuming or replacing seeds.

Parent 512's Black actor failed at ply 31, before its target ply 48. The last
recorded observation update was complete with 14,943 retained boards. The actor
asserted on an error/interruption/guard field but exited before returning that
row, so the precise cause is not yet known. This is not evidence of exhaustion.

Run one development-only replay of that actor's recorded private RPC stream,
with identical seeds, native library, controller, UCI initialization, fixed 128
iterations, 20-second search allowance and complete off-clock belief updates.
The only change is a wrapper recording the original returned move and diagnostic
row immediately before the original actor's assertions. Exceptions are recorded
and re-raised. The wrapper does not change decisions, budgets, RNG or recovery.
No referee board or opponent physical move is supplied to the actor.

Require every previously completed private update and search move, solved policy,
controller/belief digest and UCI-history digest to match the old transcript.
Only after that prefix matches inspect the final failed request. A repeated
failure identifies its diagnostic fields; a successful final request establishes
non-reproduction under this execution, not permission to revive the corpus.
Any prefix mismatch is itself a diagnostic failure. Never retry until an
explained change is separately recorded. This debugging replay is excluded from
all future training, validation and strength claims.

One disjoint four-logical-CPU lane on Sketch5, 8 GiB actor RSS, 16 GiB aggregate,
600-second supervisor bound, 150-second RPC bound. Acquire source/compute locks.
Keep commands, full private transcript, diagnostic rows, stderr, source/runtime/
input hashes and terminal status. No training, games, upload or default change.
