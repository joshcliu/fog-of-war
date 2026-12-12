# Can Fogitos v7 save its material-deficit losses?

The November 22 survey identified 37 top-20 arena losses where v7 stayed down at least three material points through two more of its own moves. The experiment compares the actual move to a single alternative that can be selected from what Fogitos could see. [Survey](v7-arena-material-2026-11-22.md) · [Sealed protocol](../benchmarks/plans/sketch5-v7-material-forks-2026-11-22-v1.json)

## Where the branches start

Each origin is our last decision with a net deficit smaller than three before the first sustained crossing. The cohort contains 16 White and 21 Black decisions. In 24 games this is the decision immediately preceding the opponent's capture. In ten games locating the last such decision requires backing up one additional full move, in two it requires two, and in one it requires three. Against duck this gives move 33, with Fogitos still down one pawn and able to choose whether to play Qf7. Enrollment uses referee truth retrospectively. [All 37 prefixes, clocks and replay fingerprints](../results/arena-v7-material-2026-11-22/fork-origins.json)

## What counts as a save

Replay both players' private observations and their own accepted moves from the start, using the public clocks. At the chosen turn, export v7's current private search boards and weights. For each common legal move estimate how frequently the opponent can leave us at least three down after a capture and up to two further same-square recaptures. V7 can change its move when that risk falls by at least ten percentage points and immediate king exposure does not increase. When alternatives tie on risk, v7's existing action utilities break the tie. Unsupported or ambiguous choices retain the original move. All choices are sealed before playing either branch. The exchange heuristic is deliberately limited to a short tactical sequence. [Private selector](../benchmarks/arena_v7_material/safer.py)

Both continuations inherit the same reconstructed state, recorded clocks and paired future random streams. Frozen v7 controls both seats from then on. Count original-branch losses that become wins or draws. Report the reverse changes, the full score table, forfeits, and uncertainty across the 37 origins. Equal moves share one continuation and contribute exactly zero. The historical opponents' binaries, search trees and random seeds are unavailable. The archived focal move's time charge is used on both branches and the selector's extra analysis time is measured separately. This tests choices in selected positions under v7 continuation. It cannot establish a field-wide strength change or the exact outcome against the original opponent.

## Low-clock reconstruction

The main run qualified the same-move clone in both colors and completed 36 origins. On the remaining White position against Crimson Fog, the focal clock was 2.746553 seconds. One prefix worker failed to reply within the harness's drain window before any move was proposed or any branch played. The public replay cannot identify which internal worker v7 used in the arena. An isolated completion on fresh seeds uses the production supervisor's queue and standby handling through the entire prefix. It retains the sealed selector and shares one terminal continuation when the original action is kept. All 36 completed origins remain sealed. [Completion protocol](../benchmarks/plans/sketch5-v7-material-low-clock-2026-11-22-v1.json) · [Original failure record](../results/sketch5-v7-material-forks-2026-11-22-v1/failure.json)

## Results

All 37 origins have terminal outcomes, with 25 changed decisions and 12 unchanged decisions sharing their original continuation. The 62 distinct scored games finished without forfeits. The historical move scored 3.5/37 under v7 continuation. The safer selector scored 4.5/37. The improvement was 2.7 percentage points with a paired 95% bootstrap interval of −6.8 to +12.2. The protocol's threshold for a follow-up strength test was missed. The initial reconstruction failure remains in the main study. The separate final reconstruction reached the decision with four pending requests, used the standby action c2g6, and lost. [Combined results and every origin](../results/sketch5-v7-material-low-clock-2026-11-22-v1/combined.json)

| Historical move branch | Safer move branch | Positions |
|---|---|---:|
| Loss | Win | 2 |
| Loss | Draw | 1 |
| Win | Loss | 1 |
| Draw | Loss | 1 |
| Loss | Loss | 30 |
| Win | Win | 2 |

The two losses converted to wins came from the Crimson Fog position on White move 39 (Be2 instead of Ra1) and the IAmAVirus position on White move 18 (f5 instead of Qe3). A loss against the historical move became a draw in another origin. All counts in this table compare the two simulated continuations. The historical arena result was a loss at every origin by construction. The reconstructed controller chose the actual historical move on 11 of 37 turns, including the low-clock standby. [Crimson Fog replay](https://www.mit.edu/~6.7980/fow/?tab=arena&game=fqczk314) · [IAmAVirus replay](https://www.mit.edu/~6.7980/fow/?tab=arena&game=jixajmck)

In an exploratory check four plies after the intervention, all 25 changed pairs were still playing in both arms. The actual boards were down at least three in 24 historical-move continuations and 12 alternative continuations. The change prevented 12 such deficits and introduced zero. Nine of the 12 avoided deficits still produced two losses. In the duck example, 74 reconstructed on-history search roots gave Qf7 a 49.7% weighted chance of being down at least three after an exchange. Qf4 gave 0% under that short calculation. Both branches lost. After Qf4 the continuation went Rc7, Qf6, Qxf6, demonstrating how the next decision can recreate the danger. The v7 search targets 32 roots and can retain additional roots from earlier turns. All counterfactual selection and terminal continuation results are conditional on the reconstructed beliefs, the reused historical focal time cost, the surrogate opponent and the single sampled future per origin. [Verified choices, material and terminal replays](../results/sketch5-v7-material-low-clock-2026-11-22-v1/replay-audit.json)
