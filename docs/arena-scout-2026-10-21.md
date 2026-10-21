# Public arena scouting — October 21, 2026

The new sample supplies a useful distinction: an invisible king threat can be
present in a small, exact belief set and still require a different decision.
It does not yet support another bot variant. Keep the three current strength
screens fixed; use these positions to diagnose their eventual results.

## Collection and comparison

The top four teams still use yesterday's versions: Greek Gift v25, Knight Vision
v36, Strongly Invisible v37, and Decent Chess Bot v6. Snapshot ratings were
2346.5, 2103.2, 2097.1, and 2059.9 respectively. These are team ratings across
versions, not estimates of the current version's isolated strength.

Using the [official public API](https://www.mit.edu/~6.7980/fow/api.html), the
collector selected the newest two unseen wins and two unseen losses for each
team/color cell, from at most 12 returned games per cell. Games had to be newer
than the preceding review and match the exact played version. This yielded
32 team/game observations and **28 distinct new games**, with no overlap with
the previous 110. All requests were sequential and spaced at least 1.05 seconds
apart. Cached selections and completed replays are reused on resume.

This outcome-stratified convenience sample deliberately contains losses. Its
win rates and motif frequencies are not tournament estimates. It also excludes
draws by design. Every recorded move was replayed and its resulting board
checked against the official replay.

Opening choices remain broadly consistent with the
[previous scouting report](arena-scout-2026-10-20.md):

| Team | White first moves, four games | Black first moves, four games | Castled by own move 10, White / Black |
| --- | --- | --- | --- |
| Greek Gift | d4 ×4 | c6 ×3, Nc6 ×1 | 3 / 3 |
| Knight Vision | d4 ×3, c4 ×1 | c5 ×3, d5 ×1 | 2 / 0 |
| Strongly Invisible | c4 ×2, d4 ×2 | Nc6 ×4 | 2 / 4 |
| Decent Chess Bot | d4 ×4 | e5 ×3, d5 ×1 | 1 / 2 |

The first Black decisions again share identical recorded private histories.
Some continuations vary under identical histories too: Knight Vision played
both ...a6 and ...b5 after ...c5. This does not establish deliberate mixing,
optimal frequencies, or a benefit from copying an opening. Yesterday's local
d4 and c6/Nf6 tests failed their advancement criteria; they remain negative
results.

## A hidden check on move four

[Strongly Invisible–Mist Opportunities](https://www.mit.edu/~6.7980/fow/?tab=arena&game=a9l6j6zq)
ended after **1.d4 c6 2.c4 d5 3.cxd5 Qa5 4.Qa4**. The queen on a5 attacks
the king on e1 along b4–c3–d2. White's observation is identical before and
after ...Qa5; the queen becomes visible only after White commits Qa4. White
still had about 172 seconds, so this was not a timeout. The browser replay
was inspected at ply 6 from both players' perspectives.

Our frozen incumbent's tracker reconstructed White's private observations and
own moves with **18 exact feasible states**, including the true board, without
any reduction. Qa4 loses immediately in one of those 18 states. **Nc3, Nd2,
Bd2, Qd2, and b4 have zero immediate losses across all 18.** These fractions
weight feasible worlds uniformly; they are not posterior probabilities.

This is a clean fixture for distinguishing belief coverage from the use of
represented threats. It does not show that our complete bot would choose Qa4,
reconstruct Strongly Invisible's internals, or prove that one of the five
alternatives wins the game. No full-search counterfactual has been run here.
The existing opt-in threat-search experiment is the relevant candidate to
diagnose first, after its locked screen is complete.

## Hidden pawn control in a long endgame

[Greek Gift–Decent Chess Bot](https://www.mit.edu/~6.7980/fow/?tab=arena&game=hq0nkbhf)
reached a pawn-only ending at ply 336. White then advanced f4–f5–f6, and
**171...Ke7** stepped into the hidden f6 pawn's attack. Before that move Black
could see only ten squares and no opposing piece. The same pawn was last
visible to Black on f4 at ply 237, then disappeared until the losing move.
This identity trace uses the replay's true board, not information available
to the defender.

The defender POV and true board were inspected at ply 341. Five alternatives
avoid immediate loss on the true board: Ke8, Kc8, Kd7, Kc7, and c5. Their
safety across Black's full information set is unverified. The example motivates
retaining possible pawn advances in endgame beliefs; it does not justify a
blanket pawn or king-move penalty.

Both bots were still operating near the two-second increment. Over the last
ten decisions, White used roughly 1.99–2.00 seconds and Black 2.02–2.03 seconds
per turn, ending with 12.04 and 8.58 seconds left. The finish demonstrates
continued play under low clocks, not an efficient conversion policy: the game
lasted 171 moves and contained long sequences of shuffling.

## Other observations and next steps

In [Knight Vision–Greek Gift](https://www.mit.edu/~6.7980/fow/?tab=arena&game=uvrkmsxv),
White's queen moved g5–d8–g5, taking a knight on d8. The returning queen was
hidden at the final decision, and ...f3 left Black's king on g7 attacked.
Three king retreats are immediately safe on the true board. This is another
case where current visibility alone omits a consequential attacker.

All 28 games ended with a capturable king, and every final position involved
a previously hidden attacker. In 19, the king was already attacked before
the losing move. Only two final positions had no immediately safe move on the
true board. In 22, the last opponent move left the loser's observation exactly
unchanged. These counts describe this selected sample only.

The median of each game's median charged decision time, within the eight
team/color cells, ranged from 3.20 to 5.41 seconds. Charged time includes more
than search, and public hardware differs from ours. This is not a matched-budget
comparison and does not justify increasing our one-second search ceiling.

No additional opening or safety flag was introduced, no timed batch was
duplicated, and no default changed. The public positions sharpen diagnostic
questions for the ongoing threat-search and evaluator work. Any later change
still needs a declared matched-budget screen and fresh confirmation seeds.
These inspected fixtures are development data, not confirmation evidence.

Evidence is in the [study index](../benchmarks/studies/arena-scout-2026-10-21.json)
and [complete archive](../benchmarks/studies/arena-scout-2026-10-21.json.gz).
The local `inspection-ledger.json` records all inspected IDs, played versions,
replay hashes, and deeper case reviews. The native belief audit used the frozen
incumbent, with binary hash recorded in `belief-audit.json`, under the shared
compute lock. The analysis and audit completed successfully.
