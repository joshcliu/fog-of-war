# Existing guard optimization under reduced compute

The stopped CPU diagnostic found an incomplete catastrophe guard after a
completed search. The new [protocol](../benchmarks/plans/macos-catastrophe-cpu-stress-2026-11-06-v1.json)
compares the frozen parent with the already implemented catastrophe shortcut on
all three frozen private snapshots, using fresh seeds. It does not change the
candidate in the running Linux screen or resume the stopped CPU cohort.

The hypothesis is narrow: avoid unnecessary alternative scans when the existing
policy would retain its input, preserving completed decisions while allowing
more defensive stages to finish under a wall deadline. Two fixed-work seeds in
each context must match full controller fingerprints before timed comparisons.
Then 24 decisions compare both arms at full and one-third scheduled time, with
matched support, private history, seed, clocks and cold evaluator state.

This protocol explicitly counts a caught commit deadline with a legal retained
checkpoint as incomplete work. It does not classify it as a successful guard.
Seven corruption checks reject invalid/error checkpoints; all unrelated errors,
illegal actions, evaluator restarts and timing/provenance failures stop the
study. The earlier diagnostic's gate remains failed, and its two unattempted
decisions remain stopped. No old validation rule is edited.

The mechanism gate requires at least one additional complete check and zero
reverse cases across every paired timed comparison. Changed moves are reported
without assuming improved strength. No new games or promotion follow from this
diagnostic. The independently running Linux screen and its complete-cohort audit
remain the strength evidence for this candidate.

## Completed diagnostic

All 39 processes completed. The metadata review passed with 378 source pins,
six fixed-work parity pairs and 12 timed comparisons; every owned worker and
evaluator process group was cleaned up. The protocol's selection prose says
"12 fixedwork comparisons"; its declared procedure and runner execute 12
fixed-work decisions, or six parent/shortcut pairs. All six passed.

The mechanism gate passed: the shortcut completed two defensive checks that the
parent left incomplete, with zero reverse cases and zero changed final moves
across the 12 timed comparisons. Both improvements occurred in the 31,214-board
context under reduced scheduling. At seed 72020101, the slowed parent used
4.150 seconds and left its guard incomplete; the shortcut used 3.542 seconds
and completed it. Both chose the same legal move. Neither arm reported an outer
caught deadline in this follow-up; internally interrupted guards are recorded
separately and are not counted as complete.

The measured calibration wall-time ratio was 3.248. This supports a narrow
claim about guard completion under reduced scheduled compute. These development
snapshots, Mac runtime and cold evaluator do not reproduce arena execution, and
unchanged moves do not establish improved playing strength. The earlier CPU
diagnostic remains stopped with its failure preserved. The independent Linux
screen was still running at the 03:29 UTC check: 11 points from 15 games
(10W/2D/3L), zero failures, nine games outstanding.

Evidence: `results/macos-catastrophe-cpu-stress-2026-11-06-v1/result.json` and
`completed-metadata-review.json` in the same directory. No default or arena
submission changed.
