# Diagnostic continuation: classify the retained-policy stop

The first diagnostic reproduced the original failure after all 15 earlier Black
search decisions and their private/solver/UCI state matched. At ply 31, the bot
returned legal `c8e6` in 0.527 seconds, with 14,943 belief worlds, no error,
clean UCI and a retained completed policy at iteration 96. Its
`searchInterrupted` flag caused the exact-128-iterations harness to abort.

This is inconsistent with spending the 20-second allowance. The runtime uses
the same `BudgetExpired` exception for its 8,192-node tree cap as for deadlines,
and swallows the reason when returning an earlier completed solution. Tree
capacity is therefore the leading explanation, but was not recorded in V1.

V2 repeats only this consumed private debugging transcript, preserving all prior
prefix equivalence checks. Its wrapper additionally records the message when a
`BudgetExpired` instance is constructed, without changing the exception, and
reads native tree-size counters after the move returns. Budgets, caps, solver,
RNG, checkpoint and assertions stay unchanged. No new source game, training,
seed replacement, failed-corpus continuation or strength claim follows.

Use the same one-lane/8-GiB/600-second diagnostic limits. Require prior exact
parity and inspect one final request, once. Preserve both diagnostics and the
failed corpus. This determines which legitimate bounded-work endpoints a future
fresh collection may support; it does not retrospectively admit V1.
