# Which opening plans travel well into fog chess?

I rescored 1,092 archived games with conventional Stockfish 14. Three datasets answer different questions. The 384-game v6 opening grid assigned plans before play. The 508 Greek Gift v30 games against 28 teams show which formations an expert actually reached. The 200 games of the connected opening book on Fogitos v7 show how some of those formations transferred to our player against frozen v7. The scores of these datasets are kept separate. [Opening grid](../results/local-v7-fog-opening-families-2026-11-22-v1/assigned-grid.json) · [Greek Gift and Fogitos results](../results/local-v7-fog-opening-families-2026-11-22-v1/result.json)

## Assigned plans

In the v6 experiment each seat either played its ordinary policy or received one of three two-move plans. Search could keep a tactical capture. Both seats played normally after the opening. Each policy met all four opposing policies on identical seed families. The second half of the experiment used twelve fresh seed families. That gives 48 validation games for each plan, with two overlapping seat perspectives on the same 192 games.

The middle columns below are median paired differences in ordinary Stockfish centipawns from the relevant seat's perspective. The comparison pairs the plan and ordinary play against the same opponent plan and seed. Positive values favor the opening plan. The last two columns include every assigned fog game. Stockfish used a fresh hash for each full position, one thread and depth 13. We evaluated only histories legal throughout in orthodox chess and reaching the specified ply. The evaluation columns have 46–48 pairs each. [Per-game inputs and assignments](../results/local-v7-fog-opening-families-2026-11-22-v1/assigned-games.json) · [Evaluations](../results/local-v7-fog-opening-families-2026-11-22-v1/assigned-evaluations.json)

| Assigned plan | After move 2 | After move 6 | Fog points | Ordinary same seat |
|---|---:|---:|---:|---:|
| White e4, d4 | +14 | −3 | 29/48 | 27½/48 |
| White d4, c4 | 0 | +13.5 | 29/48 | 27½/48 |
| White Nf3, g3 | −21 | −28.5 | 27½/48 | 27½/48 |
| Black …e6, …d5 | +14 | +31 | 23/48 | 22½/48 |
| Black …c6, …d5 | 0 | 0 | 16½/48 | 22½/48 |
| Black …Nf6, …g6 | −15 | −8 | 17/48 | 22½/48 |

The …c6, …d5 plan lost six validation points relative to ordinary Black. A bootstrap over its twelve whole seed families gives a 95% interval of −21.9 to −2.1 percentage points. On the earlier twelve training families the same plan gained two points. White's Nf3, g3 scored equally with ordinary White in validation and nine points worse in training. Black's …Nf6, …g6 was below ordinary in both halves. The four opponents are different opening policies on the same v6 engine. These comparisons support a discrepancy between the full-board evaluation and practical fog results, and leave considerable uncertainty about transfer to other engines. [Complete grid, both halves and opponent breakdown](../results/local-v7-fog-opening-families-2026-11-22-v1/assigned-grid.json)

## Observed multi-move families

The paths in this table describe the player's first three own moves. They allow the opponent's moves and later continuation to vary. The Stockfish score is the median absolute evaluation from the focal seat after both sides' sixth move. Only the archived games with an orthodox-legal path have an evaluation. All games in the table entered that evaluation as well as the fog score.

| Formation | Greek Gift points | Stockfish, Greek Gift boards | Book on v7 points | Stockfish, v7 boards |
|---|---:|---:|---:|---:|
| White d4, Bf4, e3 | 39½/46 | +52.5 cp | 29½/47 | +41 cp |
| White d4, c4, cxd5 | 48/53 | +62 cp | 22/36 | +57 cp |
| Black …Nf6, …g6, …Bg7 | 34½/44 | −40 cp | 2½/10 | −55 cp |

Greek Gift's strong overall play and different opposition make raw cross-player win rates unsuitable for attributing opening strength. Within Greek Gift’s White games there were ten opponent teams with both White plans at a common private history, against the same opponent version. Equal weighting across those ten teams put Bf4/e3 **3.4 percentage points behind** in terminal score while the relative median Stockfish assessment favored it by **22.8 cp** on average within the matched groups. There were only 33 and 42 games in those groups, with wins for Greek Gift in most games. The comparison still conditions on the later occurrence of e3 or cxd5. Neither it nor the unadjusted comparison estimates what happens when we assign the plan beforehand.

A stronger warning about opening labels came after White's d4 and Nc3. Greek Gift followed with e4 in 51 games and Bf4 in 31. Across its recurring private histories and identical opponent versions there were **zero matched groups** where both third moves occurred. The two apparent choices arose in different circumstances. Outcome comparisons for them would compare those circumstances as well as the decisions. [All histories, blind spots and matched groups](../results/local-v7-fog-opening-families-2026-11-22-v1/result.json)

## What makes a formation easy to continue in fog?

At each seat's fourth, fifth and sixth decisions we selected its most frequent exact private history with at least eight v30 games and two distinct orthodox full positions. For each hidden position, Stockfish ranked all moves that were legal in orthodox chess in every member of that group. We compared two quantities. A player who sees the full board takes its highest-rated move in each world. The fog player takes the single move with the best mean score over the same worlds, weighted by their empirical frequency. The difference measures how sensitive the decision is to hidden pieces under this evaluator. Coverage is limited to worlds that appeared in the archive. Centipawns are clipped to ±500 for this measure. The recorded moves and private sightings identify each group and the full board is used only for scoring afterward. [Moves, worlds and full rankings](../results/local-v7-fog-opening-families-2026-11-22-v1/result.json)

Two examples also received a depth-13 check after the first analysis. In 29 White games across 13 teams, d4, Bf4 and e3 led to the same fourth-move private history on nine different piece diagrams. Having to choose one move cost 4.4 cp at depth 11 and 5.3 cp at depth 13. In 29 Black games across 14 teams, …c6, …d5, …g6 and …Nf6 led to the same fifth-move private history on 14 distinct piece diagrams. The corresponding costs were 31.4 and 27.8 cp. Choosing each shared move using only games against other opponents put the depth-13 costs at 7.1 and 37.8 cp respectively. The exact preferred White move changed with depth. Both depths still indicate that several White continuations travel well across the observed positions. These examples involve different seats and move numbers, so their gap describes the decisions and cannot establish a color or opening advantage. [Depth and opponent-holdout checks](../results/local-v7-fog-opening-families-2026-11-22-v1/depth-check.json)

## Next comparison on v7

Include a third candidate chosen specifically for fog. On development games, search over private move orders for a setup where our own good replies agree across plausible boards and the opponent's good replies depend on pieces they cannot distinguish. Allow a modest orthodox concession when ranking these candidates. Learn its conditional moves on development openings, freeze the whole plan, and use fresh games against an unseen style to test it. This would give an unconventional opening a chance to emerge without choosing it for a lucky archived win rate.

Test *plans with private branches* through own move six. White can develop the bishop outside the pawn chain, support the center with e3 and develop a knight, or challenge the center with c4 and develop around the resulting pawn structure. For Black, compare occupying d5 with …c6 support to developing the kingside bishop behind …g6. These are separate color experiments. Each plan needs explicit responses to a visible pawn challenge and a newly exposed piece, an immediate king-capture rule, and a handoff to v7 on unsupported observations. The ordinary and plan arms get the same search and clock. Assign plans before move one and keep off-book games in the score.

Use ordinary Stockfish to characterize the resulting positions and eventual fog points to decide which plans advance. Compare average and worst-opponent gains against frozen v7, Auxiliary and Misty v4 plus an opponent style held out during design. A single outlier opponent can make the minimum noisy, so report per-opponent paired intervals and independent replication. For a plan suggesting a real reversal, cross the opening assignment with ordinary private observations versus full-board information for both continuation players, keeping the king-capture rules and search budget fixed. This isolates an information effect from changed game rules and differences between the two engines. Record which side first faces a consequential choice that depends on hidden pieces and show the alternative continuations from that private position.

