# Repetition-aware terminal bounds: development diagnostic

The passive prototype recognized the declared opponent-forced repetition using
only private history, and its 88 published terminal certificates matched the
post-prediction referee audit. It **failed the speed/completeness gate**: only
46 of 74 applicable exact-position queries completed under the 50 ms allowance.
All 28 cancellations returned no partial result. No bot, default, native build,
strength game or current Sketch5 job changed.

## Observed mechanism

In the current cohort's B game 82810002 White, the bot drew at ply 108 while
seven material points ahead. It had an exact, untruncated singleton at the
last four decisions. Every commit guard completed without changing those moves.
The repeated rook move received approximately 0.8782 from the search, above
the promotion's 0.8455 at ply 106. These are engine values, not calibrated win
probabilities. The final sequence was `Rd4-d6, ...Kh8-g7, Rd6-d4, ...Kg7-h8`
twice. The second return to h8 ended the game.

This resembles the conversion concern in
[Misty issue #9](https://github.com/brianhliou/misty/issues/9), but our opponent
still had two pawns; it was not the issue's bare-king example. A material lead
does not establish a forced win. Source inspection confirms that sampled roots
are introduced by FEN and that native expansion identifies missing-king
terminals; the existing passive private repetition ledger is not wired into
move selection. We are testing one specific missing-history mechanism, not
claiming it explains every lost material advantage.

The earlier exact-history ledger remembers only board states certified by a
complete, never-truncated singleton and known own moves. Its occurrence counts
are lower bounds, with Fog en-passant and castling rights in the repetition key.
The new prototype enumerates an own move and each legal opponent reply, adding
the hypothetical path to those known counts. An opponent reply that guarantees
a third occurrence caps that action at a draw against an adversarial opponent.
It does not ban draws or assume an alternative wins. Royal terminal priority
is preserved and unknown/capped beliefs produce no certificate.

## Registered test and limits

All 13 games from closed audit `-8`, both players and all 1,149 decisions, were
included. Private inputs were sealed before inference; actual opponent moves
and referee positions were used only in the subsequent audit. This is
development evidence: the B draw was the declared motivating example, not a
held-out discovery. The 19 existing contracts plus six new checks passed.

The target at White ply 106 was found: `Rd6-d4` permits `...Kg7-h8`, returning to
the positions already known at plies 100 and 104. No other repetition claims
were published. The independent reviewer verified 60 pins, all selected private
inputs, subprocess completion, cancellation accounting and the failed gate.
The largest query elapsed time was 0.050055 seconds; the failure was incomplete
queries, not exceeding the 20 ms elapsed tolerance.

V1 also deliberately omits the 50-move rule. A general implementation cannot
allow hypothetical play to continue after an earlier 50-move draw and then
claim an opponent-forced loss. None of these exact inputs was near that boundary
(maximum halfmove count seven), so it did not affect the recorded certificates.
This omission must be addressed before any production qualification. Passing
finite certificates would not by itself establish a generally sound integration.

The next bounded design is to index historical positions with at least two
certified occurrences and check only transitions into those positions. That
avoids expensive general two-ply terminal enumeration on opening singletons.
It needs its own correctness, cancellation and rule-boundary qualification,
then separate unchanged-budget safety and strength tests. No reroll, larger
allowance or relaxed gate follows this failed version.

## Evidence

- [Protocol](../benchmarks/plans/local-misty-repetition-reply-2026-11-11-v1.json)
- [Passive prototype](../benchmarks/misty_repetition/reply_bound.py)
- [Gate](../results/local-misty-repetition-reply-2026-11-11-v1/gate.json)
- [Private predictions](../results/local-misty-repetition-reply-2026-11-11-v1/private/result.json)
- [Post-prediction referee audit](../results/local-misty-repetition-reply-2026-11-11-v1/audit/result.json)
- [Independent completion review](../results/misty-repetition-reply-terminal-review-2026-11-11.json)
- [Earlier exact-history diagnostic](misty-known-repetition-2026-11-04.md)
