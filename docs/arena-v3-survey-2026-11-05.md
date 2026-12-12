# Fogitos v3: 150-game arena survey

The fixed API snapshot contains **74 wins, 11 draws and 65 losses: 79.5/150
points (53%)**. All games are the uploaded v3, not the prepared EP-repaired v4.
The sample covers 26 opponent/version combinations, with 75 games per color.
It is a descriptive tournament survey, not a controlled estimate against the
frozen incumbent. Matchmaking and opponent quality affect the score.

| Color | Wins | Draws | Losses | Points |
| --- | ---: | ---: | ---: | ---: |
| White | 42 | 9 | 24 | 46.5/75 (62%) |
| Black | 32 | 2 | 41 | 33/75 (44%) |

## What was actually examined

All 150 replays and public protocol reports were cached with hashes. Replaying
every move through our official referee reproduced every board, both private
views (**22,342 observations**), legal action, and normal terminal result. All
games used 180+2; no clock inconsistency or truncated protocol was found. Every
normal loss received a final-six-own-decisions attack/safe-action audit.
Truth was used retrospectively, not as bot input. Eight selected Fogitos private
stderr logs were read through authenticated access; no credential is saved.

The browser review includes the Czechmate failure (plies 15–17, Black), RATIRL
(65/69, Black), Sausage (12/14, White), Mist Opportunities (39, Black), and the
seven-ply Farsight loss (6, White). The HYPOTHERMIA and other loss explanations
also use the verified private frames. This is not a claim of manually watching
all 150 games or reproducing their original search samples.

## Runtime versus decision failures

Only **one** loss is a process failure: [hz1gh3cp](https://www.mit.edu/~6.7980/fow/?tab=arena&game=hz1gh3cp).
The other **64** losses ended normally with our king capturable. There were no
reported clock, memory, startup, illegal-move, or stderr-limit failures in the
other games. The known EP serializer exception and its verified repair are
covered in [the repair report](fogitos-v4-ep-repair-2026-11-05.md).

Across 5,508 Fogitos moves, charged time was median **3.846 s**, 95th percentile
**4.857 s**, and maximum **4.984 s**. On losses, the final clock had median
**124.669 s** and minimum **72.292 s**. Startup took median **2.245 s**, maximum
**2.557 s**, well below the 15-second limit. These numbers measure total charged
turn time, not pure search or numbers of evaluated nodes. Spending more seconds
is not the first explanation to test.

The [current official runtime description](https://www.mit.edu/~6.7980/fow/starter/README.md)
is byte-identical to our cached README. It specifies gVisor, two physical cores /
four hardware threads, **4 GiB per bot**, RAM-backed writable files, and whole
process-tree suspension between turns. Our Sketch5 worker uses the same core
count but an **8 GiB address-space limit**, native Linux rather than gVisor,
and different hardware. Those are real validation gaps, not evidence of an
observed OOM or slowdown. gVisor does not support the THP control we use on
Sketch5; the deployment launcher explicitly tolerates this and logs a warning.

The local referee does not freeze processes unless supplied a turn controller.
However, our submitted adapter queues observations and does all belief/search
work only after a clock prompt. It does not intentionally ponder for free.
Public protocols cannot establish equal native work per second across hosts.

## Strong evidence of emergency-policy collapse

**13 losses** ended with at least three consecutive actions exactly matching
the controller's `min(legal, key=uci)` emergency choice; **none of the 74 wins**
did. One draw also had such a tail. Twelve losses contained a run of at least
five matching actions; one contained twenty. These are signatures, not recovered
production telemetry: ordinary search can sometimes select the same move.

Timing strengthens the hypothesis. For example, in
[49e8hm8r](https://www.mit.edu/~6.7980/fow/?tab=arena&game=49e8hm8r), the last two
actions are exactly the emergency choices. They took 3.053 and 3.030 seconds;
the idle-recovery cutoff implied by the input clocks was 3.045 and 3.024 seconds.
The approximately one-second search reserve was left unused. Similar matching
timing accompanies the long rook-shuffling tails against Gravel Road and
IAmAVirus. Another Mist Opportunities loss ended in a 16-action matching tail
with approximately 2–4 ms decisions, consistent with already-completed empty
enumeration rather than an unfinished recovery. Neither pattern proves the
internal cause without counters.

Six normal losses had a **provable visible attack after the chosen move and at
least one true-safe alternative**. All six final moves match the emergency
choice. This includes `20...Ra5` while a visible Nf6 attacks Kg8 in 49e8hm8r;
`...Bxf6` or a king escape was safe in the actual board. The safety conclusion
does not mean the alternative guarantees a win, or that all hidden worlds are
safe. It does establish that the final move ignored an attack already knowable
from the observation.

There is a code-level reason this can happen: the emergency choice is initialized
before search, while the sampled king guard is prepared inside successful
search. Empty belief can bypass that guard entirely. Fixing only the searched
move's guard does not make the emergency path safe.

The seven non-crash private logs inspected contain only the unsupported-THP
notice. Production decision metrics are written into a temporary JSONL file,
which the arena does not return. Thus we cannot yet distinguish sampled support
loss, unfinished enumeration, or a search interruption for each rated decision.
Compact, bounded stderr telemetry is a high-priority release requirement.

## An opening can lose information before the final blunder

The especially short [Farsight game wdf97lu3](https://www.mit.edu/~6.7980/fow/?tab=arena&game=wdf97lu3)
went `1.e4 d5 2.exd5 Qxd5 3.d4 Qa5 4.Be3`, ending immediately because the hidden
queen attacks e1. Fogitos used about 4.75 seconds on its last decision; the move
does not match the emergency choice.

A fresh exact reconstruction used only White's observations and recorded own
actions. It found one compatible board through ply 5, then **eight** at ply 6,
with the queen at e4, a5, f5, c6, d6, e6, d7, or d8. No sampling or pruning was
needed. `Be3` loses immediately in **1/8** compatible boards, tied for the
minimum; `Nc3` at that later decision loses in 2/8. Every minimum-count-risk
action loses to Qa5. Uniform support counts are not calibrated probabilities
of this opponent's moves. The result cautions against calling the final move
obviously irrational or assuming more particles alone would fix it.

The earlier choice is more revealing. From the unique private board after
`2...Qxd5`, enumerate each candidate own move, every non-suicidal opponent reply,
and the resulting private-observation groups. After `3.d4`, one eight-board group
has **no response safe in every compatible board**. After `3.Nc3`, every such
group admits at least one response that survives the next move in all of its
worlds. Twenty-six of the 29 legal earlier actions pass this limited criterion;
d3, d4, and Ke2 do not. This is a bounded survival audit, not a proof of a win or
an exhaustive strategic recommendation.

The other early [Sausage loss zwiajhd5](https://www.mit.edu/~6.7980/fow/?tab=arena&game=zwiajhd5)
used a queen/bishop attack on f2. Qf6 was hidden before our seventh move, then
`...Qxf2` made the attack visible. By the final decision, no action was safe even
in the true board. An escape override on the last move would have been too late.

## Earlier traps and material deterioration

### November 6: distinguish a temporary capture from a sustained lead

The user's observation about losing material advantages was checked against all
64 normal losses in this fixed snapshot. Twenty games briefly reached a lead of
at least five conventional material points, but only four retained that lead
across three consecutive Fogitos decision positions, measured after opponent
replies. Raw maxima can sit halfway through exchanges; they do not identify
twenty objectively winning positions. None of the normal losses ended five
points ahead; only three ended at least three points ahead.

The four sustained five-point-lead losses were `ttwndcc6`, `nz9qz40z`,
`2ndkpoui`, and `zx2ygrq0`. The first and third each ended with eleven moves
matching the emergency selector. This is stronger evidence of degraded play
than material counts alone, although original arena telemetry is absent.
The Foggy Fischer game `nz9qz40z` lost its queen to the hidden e-file rook and
eventually finished twelve points down. These cases support investigating the
transition from normal search to poor or exhausted support, rather than assuming
that every final loss was a king blunder in an otherwise won position.

The metadata-only analysis and input hashes are saved in
`results/arena-fogitos-v3-monitor/material-lead-loss-metadata-2026-11-06.json`.
It makes no new bot decisions, uses full boards only retrospectively, and is not
a causal strength experiment. Any proposed "play safer while ahead" policy must
infer its advantage from private beliefs, never this referee material tally.

In **19/64 normal losses**, no legal move at the final decision could prevent
immediate king capture in the actual board. In the other 45, a true-safe action
existed; it was not necessarily identifiable as safe from the private view.
The final losing attacker was not provably visible in 53/64 cases. These groups
overlap and must not be added as separate causes.

Against [RATIRL vbxix3mv](https://www.mit.edu/~6.7980/fow/?tab=arena&game=vbxix3mv),
`...h6` occupied our king's only true-safe escape square before the opponent's
pawn checks. The final king move was already trapped. Against HYPOTHERMIA,
the final king move similarly followed an earlier queen/rook/bishop trap.
Forty-five normal losses ended at least five conventional material points down;
the median was **nine points down**. This is broader deterioration than a single
last-turn king-safety error, although emergency play can itself cause that loss
of material.

## A real mismatch inside the native search

The local referee matches the arena, but the **Misty native tree's terminal
definition does not**. The referee ends immediately when the previous mover's
king is attacked. Native `add_root_from_fen` and `expand_node` mark terminal only
when a king is missing. The Python rules seam likewise uses physical capture.

A locked diagnostic expanded each of the **138 actual king-capture endings**
from its preceding board. Every corresponding native child remained nonterminal.
Both native structural methods and the relevant Python helpers were checked
byte-for-byte against the released archive's source; the diagnostic used the
frozen Mac native build, not an unrecorded Linux rebuild.

There is an important mitigation: the existing `king_capture_imminent` leaf shim
assigned the correct **-1** to the previous mover in all 138 cases. Therefore
the audit does **not** show that all those positions received wrong search
values. It establishes that the tree may continue from states the arena has
already ended. Finite solving, pruning and expansion can make that difference
matter; a controlled before/after value diagnostic is still required.

The earlier [continuation-evidence study](continuation-evidence-2026-11-03.md)
already found a related synthetic belief gap but removed zero worlds in its
48 historical queries. Preserve that negative result. It did not test this
search-tree terminal correction or establish its practical value.

## Recommended order of work

1. Keep the EP exception repair as a separate correctness release. The validated
   v4 ZIP is prepared; this survey has not uploaded or activated it.
2. Export small per-turn stderr summaries: seed, ply, action source, usable worlds,
   truncation/completion, recovery time, roots/nodes/iterations and guard status.
   Test the final package under 4 GiB and turn suspension as closely as possible.
3. Add an independent private-observation safety check to the emergency path.
   Reject a provably attacked move when an alternative avoids that known attack;
   do not call an unseen square safe. Test both colors and incomplete views,
   then full games. Preserve the old fallback as the comparison arm.
4. Correct native/Python terminal semantics in an isolated arm. Distinguish the
   previous mover's exposed king from a current player who must get a turn to
   escape. Verify tree values and continuation inference before strength games.
5. Test earlier information-aware king safety and a bounded opponent-threat
   model, starting with the exact eight-world case. Avoid replacing all uncertainty
   by worst-case paranoia or selecting only frightening boards.

These proposals should be tested independently. Neither the survey nor the
development examples justify combining all changes or claiming a stronger bot.

## Reproducible evidence

### November 6 follow-up: length and search coverage

The user's follow-up distinguishes inadequate search coverage from eventual
belief exhaustion. Archived clock arithmetic on the full cohorts gives:

| Fixed cohort | Games | Mean full-move equivalents | Mean bot turn seconds |
| --- | ---: | ---: | ---: |
| Arena v3 snapshot | 150 | 36.74 | 3.53 |
| Sketch5 EP-repaired parent | 24 | 46.19 | 3.02 |
| Mac Idle Budget parent | 24 | 60.13 | 1.95 |

A full-move equivalent is two player actions. These are different opponents and
slightly different versions, not matched CPU trials; active cohorts are excluded.
Arena games are not longer in this sample. Arena own-turn duration falls from
mean 3.87 seconds at own moves 11–20 to 3.09 at 41–60, but this is conditioned on
games lasting that long. Losses retain median 124.67 seconds, minimum 72.29.
None of this rules out a search-coverage problem or identifies a timing cause.

In the completed Linux parent sample, only six of 1,107 decisions were emergency
choices, all unfinished rather than finished-empty enumeration. The Mac parent
had none in 1,442 decisions. Their median search sample remained 32 boards.
At own moves 21–40, the Linux parent had more than 1,000 current boards in
148/398 nonempty decisions and more than 32,000 in 33. Mac counts were 218/480
and 51 respectively. Both reached 262,144 retained worlds. The sampled fraction
can be tiny, but the relevant quantities are absolute sample size, diversity,
and the probability mass of threats that would change a decision. No monotonic
increase of support across the whole game was established.

For illustration, if a threat occupies 1% of a large uniformly weighted pool,
32 independent draws miss it about 72.5% of the time, versus 27.6% for 128 and
7.6% for 256. Those are sampling calculations, not measured arena probabilities
or a claim that a retained pool represents the true posterior.

The next design direction should separate persistent belief retention from
temporary search compression. Do not delete a board merely because its static
evaluation looks safe. A broad cheap scan can identify action-relevant threat
patterns, preserve diverse representatives and spend deep search on distinct
consequences. Any nonuniform allocation must preserve population masses in the
solver or use an equal-inclusion construction; unweighted threat oversampling
changes the objective. It also cannot recover states already lost from belief.

Previous static-danger weighting failed its diagnostic; equal-mass action-gap
stratification reduced surrogate error but failed its fresh usefulness gate and
often ran out of proposal-scoring time at 256 worlds. A follow-up therefore needs
a cheaper broad-screening mechanism and explicit coverage measurements, not a
rerun of the same Stockfish-weighted sampler. The ongoing expansion-statistics
screen and Linux roster stay unchanged. Before new strength games, distinguish
lost support, unfinished empty support, and missed threats within usable support
from private-history evidence and independently validate sampling/solver weights.

The standard-library-only reports are
`results/arena-fogitos-v3-monitor/length-comparison-2026-11-06.json` and
`results/arena-fogitos-v3-monitor/coverage-metadata-2026-11-06.json`.
They preserve input hashes and execute no bots, simulations or new tests.

- `benchmarks/arena_v3_survey/`: cached collection, full audit, emergency-signature,
  private-support and native-terminal audit scripts.
- `results/arena-fogitos-v3-monitor/survey-selection-2026-11-05.json`: the fixed
  cursor snapshot, exact game/version IDs and SHA-256 hashes.
- `survey-analysis-2026-11-05.json`, `survey-move-times-2026-11-05.json`,
  `survey-emergency-signatures-2026-11-05.json`,
  `survey-early-private-support-2026-11-05.json`, and
  `survey-terminal-boundary-2026-11-05.json` in that directory.
- `private-survey/`: eight sanitized team stderr responses; no saved credential.

All local diagnostics held `benchmarks/compute_slot.py`. No strength games,
training, native builds, arena changes or historical result rewrites occurred.

## Opponent/version table for the fixed survey

| Opponent | Version | Games | W / D / L | Points |
| --- | ---: | ---: | --- | ---: |
| Apricot Squad | 9 | 10 | 10 / 0 / 0 | 10 |
| Bit Gambit | 9 | 2 | 2 / 0 / 0 | 2 |
| Crimson Fog | 4 | 2 | 0 / 0 / 2 | 0 |
| Czechmate | 3 | 2 | 1 / 0 / 1 | 1 |
| Decent Chess Bot | 7 | 2 | 0 / 0 / 2 | 0 |
| Farsight | 16 | 6 | 0 / 1 / 5 | 0.5 |
| Foggy Fischer | 4 | 6 | 0 / 1 / 5 | 0.5 |
| Gravel Road | 5 | 8 | 2 / 1 / 5 | 2.5 |
| HYPOTHERMIA | 4 | 2 | 0 / 1 / 1 | 0.5 |
| IAmAVirus | 37 | 2 | 0 / 0 / 2 | 0 |
| In Pawn Sight | 6 | 16 | 11 / 2 / 3 | 12 |
| In Pawn Sight | 8 | 2 | 2 / 0 / 0 | 2 |
| Instructors | 4 | 4 | 0 / 0 / 4 | 0 |
| Knight Vision | 36 | 4 | 0 / 0 / 4 | 0 |
| Lost Signal | 26 | 4 | 2 / 1 / 1 | 2.5 |
| Mist Opportunities | 2 | 8 | 1 / 0 / 7 | 1 |
| Mu1tip13 @g3nt$ | 6 | 8 | 4 / 0 / 4 | 4 |
| RATIRL | 2 | 6 | 1 / 1 / 4 | 1.5 |
| Resting Bishop Faces | 6 | 6 | 2 / 0 / 4 | 2 |
| Sausage | 1 | 14 | 9 / 1 / 4 | 9.5 |
| TA Baseline A | 5 | 10 | 8 / 0 / 2 | 8 |
| TA Baseline P | 5 | 8 | 5 / 1 / 2 | 5.5 |
| TA Baseline S | 3 | 8 | 6 / 0 / 2 | 6 |
| Unicorns | 1 | 4 | 4 / 0 / 0 | 4 |
| baseline.py | 1 | 4 | 4 / 0 / 0 | 4 |
| duck | 6 | 2 | 0 / 1 / 1 | 0.5 |

A later leaderboard-only snapshot recorded 208 v3 games (97W/17D/94L,
105.5/208 points, 50.7%) and Elo 1649.8. Those later games have not been added
to the fixed 150-game audits above. Elo is a team-level record across versions.
