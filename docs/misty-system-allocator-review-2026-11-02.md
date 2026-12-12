# Completed allocator screen — November 2

The isolated system-allocator candidate completed all 24 normal-clock games at
**11 wins, 13 losses, 11/24 points**. The paired bootstrap 95% interval was
33.3–58.3%. It failed the 15-point screen threshold. No confirmation ran and no
default changed. The eight earlier short-clock safety games finished 2W/6L;
those are separate safety evidence, not additional strength games.

All 32 games passed the registered clock, legality, provenance and memory audits,
with zero forfeits on either side. In the screen, 977 decisions comprised 950
searched moves and 27 emergencies. Mean decision time was 3.15 seconds, median
3.83 seconds; the largest recorded decision was still 16 ms below its own turn
allowance. Maximum recorded candidate virtual memory was 331 MiB. The native
source/parity gates passed. This establishes a clean completed cohort, not a
causal claim that changing the allocator eliminates stalls on all workloads.

## What the losses actually show

All 27 emergencies had zero current-endpoint worlds **while input worlds and
unfinished enumeration remained**. They are temporary lack of usable support,
not proofs that the exhaustive compatible set is empty. Three losses ended on
emergencies. Ten ended on searched moves with current support and completed
independent king-risk tables. An earlier emergency can still affect later play;
this classification does not assign a unique cause to every loss.

**1382106 Black:** sixteen emergencies occurred, including a long run from ply
23 through 47. Search subsequently resumed before another three emergencies at
61–65. At the final decision, 262,144 input worlds remained pending and no
current endpoint was available. The emergency `a5a4` ignored the visible bishop
on e7 attacking the king on d8, and the game ended with the king capturable.
The resumed search in the middle matters: this was not irreversible logical
exhaustion. Better scheduling or a useful private-information emergency policy
remains a distinct research direction.

**1382105 Black, ply 65:** the bot captured a visible queen with `g8f7`. Its own
complete retained-belief risk table counted immediate capture risk in 60/502
worlds for that move, and 0/502 for both `g8h8` and `g8h7`. Search valued the
capture at +0.230, versus -0.372 and -0.141 for those escapes. Both escapes fell
outside the unchanged 0.2 value band, so the guard retained the capture. Referee
truth, examined only afterward, shows the hidden rook on f2 protecting f7.
Rook-on-f-file worlds were already represented among the 32 search roots.
This is an accepted strategic risk, not just a missing-root example. No
counterfactual continuation was played, so neither escape is claimed to win.

**1382110 White, ply 84:** `g1f2` captured a visible bishop and had zero recorded
risk in the guard's 1,000-world sample, yet lost immediately to a hidden rook on
b2. All 32 recorded roots omitted any black rook. The referee history shows a
black pawn promoted on b1 four plies earlier. The current belief was partial and
previously truncated, with 5,163 usable worlds and 237,722 pending input worlds.
This is a coverage warning: zero risk in retained/sample support is not a
guarantee about the true board. These records alone do not establish a promotion
rules bug or prove that every retained world lacked the rook.

**Representative win, 1382112 Black:** at ply 49 the exact belief had only two
worlds, differing in White's king/rook arrangement. The queen move `d3g6` was
safe in both and highest-valued in the recorded action table. White's next pawn
move left its king capturable. Search and both commit guards completed. This
shows the existing machinery can convert useful narrow support; it does not
justify removing opponent uncertainty in harder positions.

## Next isolated question

The pinned v1.6 profile disables resolving after 14 observed plies. The accepted
queen-capture risk above repeats the mechanism identified in the older private
risk review. Test just `gadget_opening_plies=14 -> 0`, keeping resolving active
throughout play, with all other clocks, roots, beliefs, guards and evaluator
settings fixed. This will not repair missing support, add trajectory-weighted
beliefs, or reproduce full Obscuro continual resolving. It can also make the bot
too passive. First require actual phase activation, default-off/opening parity
and paired private-history clock/legality checks. Fresh safety and strength games
require a separate frozen protocol after that diagnostic passes.

Evidence: `results/sketch5-misty-system-allocator-2026-11-02-v1/` contains the
screen and safety summaries, installation manifest, mechanism gate, per-game
replays and `completion-review.json`. The review records hashes, all final loss
decisions, four concrete private-perspective examples and separately labeled
post-decision truth. 251 available locked files were rechecked locally; seven
excluded Linux runtime assets were verified remotely by the runner before games.
