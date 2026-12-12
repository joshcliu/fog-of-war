# Public expert-policy foundation

The failed joint-belief value diagnostic does not justify a playing integration.
The new question is whether private action proposals learned from stronger
public players can improve search. This foundation qualifies data and privacy
only; it trains no model and launches no chess engines or games.

Use all 1,910 immutable, independently audited public games from the frozen
November 12 top-20 snapshot. Both players and played versions must match that
snapshot. Export action targets only for actors ranked 1–5 in it, irrespective
of outcome. The 778 qualifying physical games contain 44,756 teacher decisions.
Other actors supply their own observations for legality checks, but their moves
are never teacher labels. Do not import any private-model corpus or consumed
test families. No additional download is necessary.

Each actor encoder accepts only its side, successive observations, its own
prior moves and its current clock. It returns current observation, last-seen
contents and ages, previous observation, own castling rights, privately inferred
en passant, previous own move, ply and privately generated legal actions.
The immediate chosen move is the target, never a feature. Neither full boards,
opponent moves/views, outcome, teacher/opponent identity, rank, timestamps nor
game IDs are model inputs. Last-seen contents are stale memories, not assertions
about current hidden pieces. The future model may use only an explicitly
declared subset of this private feature boundary.

First freeze groups using metadata and physical moves only, with no outcome
selection. Join games sharing a complete physical move sequence or the first
24 plies. Also join successive encounters of the same unordered team/version
matchup when their creation timestamps are at most 30 minutes apart, transitively.
This conservatively keeps nearby color reversals together without claiming to
know the server's scheduling seeds. Form groups across the entire collection,
including games without a top-five actor, before assigning teacher records.

Assign each component by SHA256 of `95000001:GROUP_ID`, taking the first eight
hex digits modulo 10: 0–5 train, 6–7 validation, 8–9 test. The group ID is its
lexicographically smallest game ID. No reroll, outcome stratification or
teacher-dependent reassignment. Require at least 100/24/24 teacher-bearing
groups. Report teacher, side, phase, capture and legal-action counts for each
split. This holds out game groups, not entire teachers or opponents; later
generalization claims must respect that scope. No prediction is made here.

On Sketch5, compare both actors' privately generated legal sets against the
referee at every nonterminal decision in all 1,910 games. Independently verify
castling rights, inferred en-passant legality, feature history and chosen-action
membership. Recheck every original replay hash. Keep all 778 teacher-bearing
game exports, including losing and drawn games; require exactly 44,756 records.
No outcome label is emitted. Each family/game/teacher perspective/turn is to
receive equal weight at its respective level in the later fit; unequal teacher
coverage is reported, not hidden by silently duplicating a small teacher set.

Privacy controls use the first 16 teacher-bearing game IDs in lexical order and
both available teacher sides. Replacing referee truth, result, opponent views
and opponent physical moves must leave that actor's export byte-identical.
Re-encoding three evenly spaced decision prefixes must match their full-game
features. Reject deliberately corrupted remembered contents, ages, castling
rights, legal actions and targets. The audit reconstructs feature expectations
without calling the actor encoder. Synthetic blocked-pawn, en-passant, castling
and promotion fixtures precede the full export; use both colors.

Up to eight disjoint two-core/four-logical-CPU lanes under one source and compute
owner, no GPU. A worker has 2 GiB RSS and a 300-second watchdog; parent/study
limit 900 seconds, 24 GiB aggregate. Workers persist independent shards and
receipts. Stop on any integrity, privacy, legality, grouping, resource or
provenance failure, preserve every artifact and do not reroll. Frozen bots,
training code and arena submissions remain unchanged. A passing foundation
only permits a separately registered fixed-model comparison and later search
integration tests; it is not a playing-strength result.
