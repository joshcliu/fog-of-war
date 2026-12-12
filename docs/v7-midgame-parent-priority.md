# Learning which belief boards to expand

The reference is submitted Fogitos v7. The diagnostic replays its private histories with the previously checked, faster exact updater. It asks whether using cheap evidence to choose a quarter of the parent boards can save work and still preserve the actual hidden position and king threats. The classifier operates inside belief maintenance, before the far more expensive step of generating all opponent replies to each board.

## What is learned

For each sampled board, enumerate legal opponent replies. Mark the board positive if at least one reply agrees with the current observation and admits a continuation through our recorded move and the next observation of an opponent move. More than one hypothetical board can earn a positive label on the same turn. All designated negative boards fail that short continuation in hindsight. Some are still fully feasible when the bot has to make its decision.

The deployed input to the scheduler would be the hypothetical board, the private view it has just received and earlier sightings. Seventeen features include visible discrepancies by piece type, missing own pieces, remembered enemy pieces that have moved since their last sighting, and coarse material and pawn placement. The label generator has access to the following turn during training. The native selector seals the test selections before reading that turn or either referee board. A five-level decision tree is inexpensive enough to run over large arrays. Its output estimates continuation survival within this sample of games; it does not estimate the probability that a board is the unique real position.

As a concrete example, if a previously visible white knight disappears from d5, the exact checker can reject an ordinary black reply that could not capture there. History can help prioritize a compatible parent where a recently sighted black piece could plausibly have made the capture. The experiment permits even the least favored parent a positive sampling probability. The model supplies priorities only. All generated child boards must pass the same exact legal and observation checks.

## Paired tests

One large, pre-compression update per distinct four-ply opening family. The enrollment starts at own move 16, requires at least 65,536 boards on the prior decision and excludes earlier compression and reserve recovery. Applying our own move and its observation may narrow the pool before the measured opponent step. The study enrolls 40 training openings, eight validation openings, 14 native-challenger test openings and 12 test openings against other families (nine Misty, three material-greedy). The two test panels include five turns that historically took more than ten seconds across the entire belief phase.

Every test origin starts all arms on the same parent set, private transcript and sampling seed. The reference expands all parents. The three approximate arms take one board per group of four using uniform draws, a visible-discrepancy heuristic, or the fitted model. The latter two reserve a quarter of draws for uniform exploration. If the first pass is empty, they spend the time to retry the full set. The diagnostic retains the untouched origin for rollback. An empty result on the following turn counts as a failure.

The main outcome is support for the real piece placement one own turn later. Additional measures include support for the true opponent king square jointly with the opponent attack pattern around our king, current and next-turn emptiness, generated successors, and elapsed time including scoring and selection. Full-update counts at both decisions must reproduce the live archive. The design requires a measured speedup, sufficient next-turn coverage relative to full enumeration, a paired improvement over uniform sampling, and transfer before a playing test. [Registered protocol](../benchmarks/plans/sketch5-v7-parent-priority-2026-11-23-v1.json) · [Native eligibility, selection and audit](../benchmarks/v7_parent_priority/probe.cpp) · [Training and evaluation](../benchmarks/v7_parent_priority/study.py)

## Native midgame replay results

All 26 full-reference replays reproduced the two archived belief counts. The table sums measured update seconds across openings. The placement columns count positions where the pool contains all the real pieces on their correct squares. They do not require identical draw counters, castling rights, or en passant metadata.

| Expansion rule | Opponent replies generated | Update seconds | Following update seconds | True placement now | True placement one turn later |
|---|---:|---:|---:|---:|---:|
| Full v7-compatible update | 435.7M | 39.26 | 38.13 | 23/26 | 23/26 |
| Uniform quarter | 108.9M | 14.28 | 31.95 | 14/26 | 18/26 |
| Visibility-weighted quarter | 108.9M | 16.37 | 32.17 | 14/26 | 18/26 |
| Learned quarter | 108.9M | 16.19 | 32.61 | 14/26 | 18/26 |

The learned and uniform schedules retained the true placement on precisely the same 18 following turns. Compared with full expansion, the learned schedule gained it twice and lost it seven times. Full enumeration at the target can itself trigger the engine's four-million-board compression. The paired mean placement difference was −19.2 percentage points, with a 95% opening-bootstrap interval of −42.3 to 0. All four rules represented the real king square and local attack pattern in all 26 positions. None entered an empty belief. An occupied pool and the correct king square therefore both concealed some losses of full placement support.

The fitted tree's validation Brier score was 0.147 versus 0.238 for the constant model, yet its average within-position AUC was 0.453 on the seven validation positions with both surviving and eliminated parents. The eighth had only positives. Predicting that a particular turn will eliminate many boards helps a pooled probability score even when the model gives most boards in that turn the same priority. The complete replay failed the protected coverage and improvement gates and did not proceed to games. [Native results](../results/sketch5-v7-parent-priority-2026-11-23-v1/result.json) · [Independent audit](../results/local-v7-parent-priority-audit-2026-11-23-v1.json)

## Learning from pairs within the same turn

The follow-up holds the 17 features and the 40 training histories fixed. A linear ranker learns from one surviving and one eliminated board from the same decision. Turn-level features that are identical in both boards contribute exactly zero to the training example. This changes both the fitting objective and the model class, so any difference measures the resulting scheduler as a whole.

We sealed another 24 distinct four-ply openings, 18 against native configurations and six against Rust Misty. Each evaluation samples complete consecutive groups of four from the actual parent pool. It measures the expected share of selected parents whose legal continuations can explain the following sighting, at one expansion per quartet and a 25% uniform exploration rate. A hindsight oracle that always picks a surviving member when one exists gives the attainable ceiling for these groups and labels. All genuine selectors see the same private evidence. This test uses no referee placement, and measures ranking and useful work rather than full-board coverage or game points. [Registered comparison](../benchmarks/plans/sketch5-v7-parent-ranking-2026-11-23-v1.json) · [Fitting and scoring](../benchmarks/v7_parent_priority/ranking.py)

The fit used 17,408 positive–negative pairs drawn from the 34 training positions with both outcome classes. Testing covered 24,184 sampled parent boards in 6,046 complete quartets. The score ranked a survivor above an eliminated board 57.0% of the time, averaged over the 15 test positions containing both classes, versus 52.2% for the previous tree. The nine positions with only one sampled outcome still count in selection yield.

| Expected future-survivor yield at one selection per quartet | Native opponents, 18 openings | Misty, 6 openings | All 24, equal opening weight |
|---|---:|---:|---:|
| Uniform | 48.19% | 66.00% | 52.64% |
| Previous tree | 48.23% | 65.99% | 52.67% |
| Same-position ranker | 48.41% | 66.13% | 52.84% |
| Perfect hindsight choice with the same 25% uniform exploration | 58.85% | 73.38% | 62.48% |

The ranker gained 0.20 percentage points versus uniform, with a paired 95% interval of −0.19 to +0.74 points. It missed the preregistered one-point improvement and positive lower bound. In 4,533 of 6,046 quartets all four boards shared the same hindsight label, so selecting a different one could not improve this metric. Even within that constraint there were 9.84 points of theoretical headroom with the exploration rate held fixed. The ranking model recovered about 2% of that headroom. The secondary independent panel covers Rust Misty alone. These are offline decisions, and the study stopped before strength matches. [Raw results](../results/sketch5-v7-parent-ranking-2026-11-23-v1/result.json) · [Reproduced weights and quartet-level audit](../results/local-v7-parent-ranking-audit-2026-11-23-v1.json)

## What to test next

On Black's move 21 in one native replay, the filter started with 1,710,226 parents. One turn later the learned quarter still held 29,556 boards. It included the actual king square and the actual attack pattern around our king, while missing the real piece layout. The full update retained the real layout among 74,875 boards. A detector that schedules recovery only when the set becomes empty would never flag this position. [Per-arm fork evidence](../results/sketch5-v7-parent-priority-2026-11-23-v1/native/9/audit.json)

A promising use of a richer model is to prioritize **groups of compatible boards under a deadline**. Group by opponent replies that could produce the actual change in our view, using the previous sighting and the exact rules. Score each group once using the history, time since each piece was seen, and the diversity of possible replies it contributes to our candidate moves. Keep the parents available for subsequent work. Reserve time for a uniform sample and for distinct immediate king threats. Only the rules engine can permanently eliminate a group by proving all its replies inconsistent. Test the learned scheduler against uniform ordering and exact group ordering with equal elapsed time, including inference. Measure time to first current board, distinct tactical replies available to search by deadline, true-placement support at the next decision, and game points on paired forks if those measures improve. Build each decision input exclusively from that player’s private history. Earlier work that learned which piece layouts look realistic improved ordinary piece location while assigning too little probability to a real queen attack. [Earlier whole-board model](king-support-and-whole-board-weights-2026-11-17.md) · [Existing exact-filter timings](v7-belief-update-tail.md)
