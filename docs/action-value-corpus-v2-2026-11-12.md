# Fresh action-value corpus V2

This is a fresh collection under the same action-conditioned learning hypothesis
as [V1](action-value-corpus-2026-11-12.md), with a qualified capacity-aware
collector. V1's 561 clean source episodes, one failed attempt and 206 unstarted
sources remain excluded; no V1 targets, sources or continuation seeds are reused.
This does not change the playing bot or promote any checkpoint.

## Prerequisites and precise policy

The [capacity qualification](action-value-capacity-findings-2026-11-12.md) passed
all 17 workers and independent review: eight fresh pairs matched 390 ordinary
decisions; the consumed capacity case preserved 31 prior decisions and two
restored follow-ups. Actor, client and stop-classifier hashes must match that
qualification. A passive corpus-reader check must pass on the nine qualified
private histories, including compressed evidence and corrupted-receipt rejection,
before source games start. All earlier failed studies remain immutable.

Use the qualified diagnostic policy: **up to 128 iterations**, the unchanged
**8,192-node tree cap**, and a **20-second search allowance**. A normal search
must finish all 128 iterations. A capacity stop is accepted only if its recorded
exception is exactly the tree-capacity guard in the search phase, a completed
policy exists, belief is nonempty, completed iterations are between 1 and 127,
and the next 256-child expansion could exceed the cap while the live tree is
still within it. Require complete private updates, legal actions, no errors or
optional guards, no unfinished evaluator operations/stops/drains/restarts/kills,
and elapsed time within the original 150 ms accounting tolerance. Every returned
decision is logged before checks, including failures. Never admit a deadline
stop as a capacity stop.

The retained policy, tree cap, evaluator, book, emergency policy, king guard,
root sampling and RNG are unchanged. Private belief updates remain off-clock
in 4,096-item chunks under the original allowance; optional material/catastrophe
guards remain bypassed equally. This estimates action values under a restricted
diagnostic continuation policy, not arena-clock strength. Both players' private
controller state and completed evaluator-query histories are restored for every
branch. All available original/copy follow-ups must match exactly.

## Fresh sources and targets

Register 768 sources, with targets cycling through
24/25/32/33/40/41/48/49/56/57/64/65. Source seeds are **99010001+10i** and
**99010002+10i**. Continuation seeds are **99200000+100i+10j**, j=0..3,
plus side offset 0/1. None of these ranges appeared numerically in a prior plan
when registered. No replacement sources, changed target windows or failed-seed
retries are permitted.

Eligibility, action selection and grouping are unchanged from V1: a searched
original move, a distinct legal scored alternative, and both private beliefs
nonempty. Choose the alternative by solved probability, then historical value,
then lexical UCI. Retain terminal/unavailable episodes. Planned splits are
0–511 train, 512–639 validation and 640–767 test. Group all identical first-24-ply
source trajectories before continuation outcomes; a cross-split family moves
entirely to train. Require at least 192/48/48 eligible families respectively.

Each eligible source yields two actions and four paired future seeds, at most
6,144 continuations. End at an official terminal state or absolute ply 256;
the latter is censored and stays an interval [0,1]. Preserve every failure and
stop new admissions on execution, provenance, private-input or integrity errors.
No silent resumption of a failed study.

## Frozen learning specification and admission

Use V1's exact private feature specification, frozen public encoder, Calibration
and Representation architectures, family/parent/action/repeat weighting, interval
loss, AdamW hyperparameters, 100 epochs per fit, validation-only epoch selection,
held-out Brier/action-choice gates and CPU latency gates. Teacher weights remain
Current seed95110001 epoch36, SHA256
`9f8d82607d6be464f19a183c181adc70f5c3282a5aa1a501e61ed625c59f763b`.
The new two fitting seeds are **99490001/99490002**, feature-contract seed
**99480001**, and 10,000-replicate group-bootstrap seed **99499001**.

Explicitly retain the requirements: censoring at most 2% overall and per split;
both Representation seeds have test Brier upper bound at most 97% of paired
Calibration lower bound with positive bootstrap lower improvement bound; action
choice gain at least 0.03 over Original with positive lower 95% bound and no
inferiority to Calibration choice; complete-query CPU p95 at most 10 ms single
and 50 ms batch32. Frozen weights, finite outputs and private-input integrity
must pass. A successful offline result only admits separate playing qualification
and fresh safety/strength tests. No top-five or stronger-bot claim follows here.

Collection does not fit automatically. Its versioned audit verifies raw private
RPC, per-decision work receipts, official referee outcomes, checkpoint contents,
exact follow-ups, grouped splits, feature privacy and every compression receipt.
Report capacity-stop counts alongside search/book/emergency counts. Train only
after that complete independent admission, under a separate execution manifest.

## Resources and preservation

Up to 64 disjoint CPU lanes of two physical cores plus SMT, two startup slots,
8 GiB RSS per worker, 160 GiB aggregate watchdog, 32 GiB host reserve and 12 GiB
workspace disk reserve. Parent/continuation wall limits are 1,800 seconds; study
wall limit four hours. Collection needs no GPU. At prelaunch, 43.9 GiB disk was
free. Compress only completed large JSON/JSONL records with verified decoded
hashes and a durable archive journal; retain parent/controller checkpoint files
needed by live continuations. Never delete old evidence.

The parent owns source and compute locks and all parallel workers. Both research
automations remain paused; public data is unchanged. No arena upload, default
change, GitHub push or external publication is authorized by this study.
