# Collector qualification V2: progress writer repair

V1 failed in its supervisor bookkeeping. Sixteen admitted workers all returned
success; the seventeenth worker was never admitted. The status writer used the
immutable artifact helper (`open('x')`) to update an existing progress file and
raised FileExistsError. The same error prevented the final terminal record.
The supervisor exited1 and was independently verified absent at13:55:23UTC;
all source hashes before/after match. Every partial artifact is preserved.

The development capacity endpoint and its two clone follow-ups passed the worker
checks. That is useful partial evidence, not a completed qualification or model
admission. This revision does not resume or replace any old attempt.

V2 uses the existing qualified atomic progress writer (`parallel.save`) for the
mutable progress document; immutable artifacts remain create-only. The passive
reviewer also allows an absent play-detail file only when that restored actor
never received a play request before a terminal board; it still checks exactly
one detail per actual request. Neither change affects actors or search.

All requirements of [the original qualification](action-value-capacity-qualification-2026-11-12.md)
remain. The eight validation pairs use **fresh** seeds98620001+10i/98620002+10i
for i=0..7, with the same targets24,25,40,41,56,57,64,65. The known failure is
again explicitly consumed debugging evidence (98315121/98315122,target31),
not a fresh validation example. The actor and stop classifier hashes remain
unchanged. Seventeen workers, up to16lanes, the same memory/time bounds, no
rerolls or automatic training. Any failure stops admission for review.
