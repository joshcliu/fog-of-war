# Buffered private telemetry qualification

The instrumented V2 corpus stopped at335parents after five logging-time
violations. All335games ended naturally; independent review checked19,524private
decisions including24smokes, zero forfeits/censoring, and unchanged50local and
1,162remote pins. The failed timing gate remains failed.49parents were never
admitted. Do not resume it or train under its completed384game requirement.

Median logging was0.916ms, p99 10.412ms and maximum492.945ms. Four violations
spent0.095–0.493seconds after capturing just0–49boards in under0.5ms; one spent
91.241ms capturing256boards. The measurements implicate synchronous file
serialization/write/flush or scheduling delays, but cannot separate these
causes. They do not show that all five stalls were filesystem latency.

## Single change and scope

Keep the frozen release, capture algorithm, independent sampling RNG, up-to256
sampled boards, private inputs and playing clocks unchanged. Replace on-turn
file writes with a bounded16MiB in-memory byte buffer. Snapshotting,
serialization, hashing and buffer allocation remain on the charged turn.
Write and flush the exact ordered records only during controller close after
the game. Record both wall and process CPU logging time, without using CPU time
to waive the original50ms wall gate. No extra search budget is granted.

A killed process can lose buffered records. Such a run fails rather than
dropping rows or silently treating incomplete data as valid. Buffer overflow,
short writes and filesystem errors propagate. Memory is bounded; close is
idempotent. There is no writer thread, background engine or off-turn search.

## Fresh diagnostic and safety checks

Job `sketch5-belief-value-buffer-2026-11-12-v1` runs on Sketch5 under the existing
source/compute owner and THP-off launch chain. It preserves V2's disjoint lanes,
two startup slots,12GiB admission per lane,32GiB memory reserve,6GiB per-worker
address limit and at most32lanes. No GPU is needed. Actual allocation is logged.

First pass the eight storage contracts: no on-turn I/O, exact ordered bytes,
bounded memory, overflow preserving prior entries, idempotent close, rejection
after close, surfaced I/O errors and short writes. Local development already
passed these; repeat on the qualified Linux interpreter.

Then run eight fixed-work logging-off/buffered comparisons on the previously
declared development private histories, with fresh seeds92800001–92800008.
Require identical raw search policies, values, iterations, roots, belief state,
digest and selected move. The buffered actor must exit cleanly before its log
is audited. Preserve the six corrupt-record rejection controls. Neither these
histories nor V2's failed games become fresh prediction holdouts.

Finally run24new32ply integrations, four balanced-color pairs against each
frozen population opponent, seeds92810001–92810012 (opponent seed+1million).
Use normal180+2clocks and unchanged search budgets. Require complete private
records, exact rules/views/legal actions, clean source hashes, zero forfeits,
logging wall time<=50ms for every decision and all existing whole-turn timing
checks. Short games are censored diagnostics, never outcome-training labels.

Any failure stops new admissions and drains active workers. Preserve it; no
same-seed retry, gate relaxation or automatic full corpus/model launch. Eight
qualification cases have900second watchdogs and integrations2400seconds each;
whole job limit2hours. A pass only qualifies this logging change. A new corpus
with fresh parent seeds and grouped splits must be registered separately.
