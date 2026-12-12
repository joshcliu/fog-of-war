# Publication work versus additional search

This is a separate design, not a modification to an active candidate or protocol.
The current growing-search controller reserves a fixed 0.4 seconds before its
search deadline for publication. It also saves a complete, current, king-checked
decision after the first solver pass and subsequent policy changes. The saved
decision can already be returned if optional later work is interrupted.

The reserve might be conservative, especially under the short safety clock. It
is not automatically wasted: final material and catastrophe checks, policy
extraction, JSON serialization and deadline margin all cost time. The earlier
direct-policy experiment failed to improve strength, so this is not a proposal
to remove those checks or replace their results blindly.

Before changing the reserve, profile 24 hash-selected, outcome-blind private
histories with the exact qualified controller. Record time from the last saved
decision through each final check, time to restore a saved decision, output
serialization, incomplete optional checks, and whether those checks changed the
move. Preserve fixed-work fingerprints and require instrumentation overhead below
5%. Use both 180+2 and 30+0.5 decisions, explicitly distinguishing preparation
outside the turn from belief work included in a live turn.

An implementation is justified only if a saved current checked decision exists
and measured publication cost is substantially below the reserved time. The next
candidate would make the reserve depend on completed publication measurements,
with a conservative floor and margin, and stop initiating optional checks when
their measured cost cannot fit. It must retain the last fully checked decision
through interruption. Predeclare the estimator and bounds before held-out tests;
do not select them from match scores. Test stale observation rejection, changing
legal actions, low clock, slow serialization and deadlines inside every optional
check. Fresh balanced games compare it with its unchanged parent and frozen v5.

This addresses useful computation rather than a fixed iteration target. It is
lower priority than establishing a reliable first policy and understanding
whole-tree solver/expansion costs. It is not part of the running fast-material
qualification, and consumes no new game or validation seeds yet.
