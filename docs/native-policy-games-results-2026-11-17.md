# Clock-driven search with direct policy publication

The repaired Native Policy RC2 completed eight safety games and all 48 normal
games on Sketch5. All 56 passed independent replay, clock, private-input,
package and startup audits; there were zero forfeits. The supervisor completed
at 20:55:46 UTC and was verified absent at 20:55:51 UTC. Actual concurrency
reached 24 disjoint four-logical-CPU lanes, with four startup slots.

| Normal-clock opponent | W–D–L | Points | Paired 95% score interval |
| --- | ---: | ---: | ---: |
| Repaired Growth 128 RC3 | 12–4–8 | 14/24 | 45.8–72.9% |
| Frozen v5 | 9–4–11 | 11/24 | 22.9–68.8% |

Both miss the registered 15-point requirement. No confirmation, promotion or
upload follows. Native Policy scored 9.5/12 as White and 4.5/12 as Black against
Growth; against v5 both colors scored 5.5/12. The short-clock safety games were
1.5/4 and 2.5/4 respectively and are excluded from the strength results.

The direct comparison isolates bypassing optional final material/catastrophe
substitutions. Both research arms retain the qualified pre-expansion checkpoint,
required king check, 128 roots, growing tree and clock formula. The comparison
against v5 changes several search components and does not isolate the deadline
repair itself. The earlier failed V1 safety cohort remains preserved.

## What the extra work did

Against v5, Native Policy's searched turns had medians of 128 roots, 22,793 tree
nodes, 721.5 solver passes and 3.483 seconds. The v5 opponent had 32 roots,
7,381 nodes, 928 passes and 2.778 seconds. These are different on-policy
positions, not a paired throughput benchmark. Against Growth, candidate and
parent medians were 766/713 passes, 24,482/23,607 nodes and 3.604/3.781 seconds.
The requested combination of broader search and more than 608 passes was
achieved descriptively; it did not establish stronger play.

Growth reused its saved checked decision on 356 of 975 normal turns. All
required king checks on searched turns completed. Native Policy needed no such
fallback in this cohort, consistent with its shorter final checking path;
that does not establish that future interruptions are impossible. The separate
forced-interruption qualification remains the evidence for the publication fix.

Native Policy had 28 empty-belief decisions among 2,197 normal decisions. Six
of its 19 losses had some empty belief; four ended empty. All 15 nonempty
terminal losses had immediate danger represented in their search roots.
Thirteen of the 19 losses ended at least three material points down, and one
ended ahead. Nonempty belief does not establish correct probability estimates.

## Earlier deterioration and concrete replays

The new passive analysis examines both sides of every normal game. A descriptive
two-ply material drop must exceed three pawn units. Of 59 candidate drops,
51 had the eventual material-losing reply represented in at least one root,
six had no roots, and two had nonempty roots missing the reply. This is not a
count of 59 mistakes: sacrifices and delayed exchanges occur in wins too.
It also does not prove the reply was adequately expanded or valued in search.

- In `population-frozen-131721409-black`, the main belief was empty at ply 27.
  Emergency `a4a3` was followed by `d1d8`, a nine-point material loss. At ply 39
  the bot had roots again but lost another rook after `c8f5 d8a8`; the latter
  reply appeared in five of 128 roots. Its nonempty final belief therefore hid
  a consequential earlier exhaustion episode.
- In `population-frozen-131721411-white`, ply 62 had 865 current worlds and
  128 roots. Search chose `f3f4`; `f6g5` then took a rook. Twenty-four roots
  represented that material loss. The decision completed 667 passes and had no
  optional guard override. This is a value/continuation question, not evidence
  that the bot lacked every relevant board.
- In `population-parent-131721406-white`, the opening was
  `e4 d5 exd5 Qxd5 d4 Qa5`. White's `Be3` exposed its king. All eight compatible
  worlds were searched, including the real one, for 858 passes. But no move was
  safe on all eight: `Be3` was fatal in one world, whereas every move avoiding
  the actual queen attack was fatal in at least two others. That realized loss
  alone does not establish an irrational choice under a uniform belief. The
  separate exact root-risk matrix agrees with all logged guard counts.
- A representative win, `population-frozen-131721404-white`, finished after
  94 plies with a 16-point material lead and no candidate empty-belief decisions.
  Strong games exist in this sample; the complete balanced scores govern selection.

The next architecture investigation is probability mass carried by the main
belief itself, rather than projecting a small independent particle filter onto
unrelated solver roots. Its design must handle transpositions and interrupted
updates without duplicating probability. This is proposed work, not an enabled
component or a new registered game run. See
[the native weighted-belief design](native-weighted-belief-design-2026-11-17.md).

Evidence:

- [Frozen protocol](../benchmarks/plans/sketch5-native-policy-games-2026-11-17-v2.json)
- [Independent 56-game review, 975 pins and 112 startups](../results/local-native-policy-v2-final-review-2026-11-17.json)
- [Both-player material/reply analysis](../results/local-native-policy-v2-material-review-2026-11-17.json)
- [Exact private queen-risk matrix](../results/local-native-policy-queen-ambiguity-2026-11-17-v1.json)
- [Passive analysis implementation](../benchmarks/compiled_reach/native_material_review.py)
- [Completed-pass repair qualification](pre-expansion-publication-results-2026-11-17.md)
