# Opening-book state correction

V1 failed before any restored-controller comparison. Five contexts stopped on
the assertion that the strategy had no policy objects; frozen v5 actually loads
an observation-keyed OpeningBook. One context had an empty reconstructed belief
and was retained as unavailable. No playing score or query-replay result exists.
All V1 sources, plan, six cases and failed outputs remain unchanged.

V2 supports precisely the pinned OpeningBook class, whose only instance field is
the immutable observation-keyed entries mapping. It explicitly serializes each
BookAction (kind, own move, note and optional private-history fingerprint) and
requires the fresh controller's entire book to match the saved book. The book is
not disabled or removed, and arbitrary policies remain rejected. The checkpoint
schema is incremented. New actor/worker/study/dispatcher files preserve V1.

All other comparison semantics, budgets and gates from the
[foundation protocol](controller-checkpoint-foundation-2026-11-12.md) remain fixed.
In its unsupported-state list, V2 replaces “policies/book” with “policies other
than the exact pinned OpeningBook.” Six fresh outcome-blind families and seeds
98120001–98120006 exclude the failed V1 families, all earlier cases and teacher
groups. Empty and terminal cases remain counted; no rerolls. No games or fitting.
