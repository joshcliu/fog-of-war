# Fogitos v11-RC17 — model the opponent inside search

RC17 tests the other agent’s idea 23. A promising move can depend on whether an opponent will find its strongest reply from its own private information. RC12c already uses recorded move tendencies to weight the boards it brings to the solver. RC17 also uses them to decide how much each opponent continuation contributes to evaluating our moves. [Original proposal, section 8](../SESSION_LOG_2026-11-29.md) · [V11 experiment inventory](v11-review.md)

## How one decision changes

Suppose two moves are available. One is worth +0.05 against either reply. The other is worth −0.10 against a strong defense and +1.00 against a plausible mistake. A solver expecting the strong defense picks the first move. If it gives the mistake 20% probability, the second move is worth +0.12 and becomes preferable. The native fixture constructs this game for both colors. Whether this occurs often enough, against an opponent as strong as v10, is the empirical question.

For each simulated opponent decision with two or more actions, the model sees that player's square observations, move number and legal actions. It uses the already-shipped table without refitting. We normalize the probabilities of its four highest-ranked replies, including ties, and assign 20% of the opponent policy to that distribution. The opponent regret solver controls the remaining 80% across **all** legal replies. The same realized policy is used in search values, simulated opponent sampling and carried reach. Our own regret updates and the safety gadget keep their ordinary policy. Both colors use the change. The clock, belief, engine, root sampling and external referee stay fixed. Twenty percent is a design choice, not an estimate of the opponent’s mistake rate. The table sees the current simulated view, not everything the opponent remembers. This can make an obvious defense look too unlikely.

The earlier forecast trial already gives a reason this could fail. In 68 actual replies, a mixed forecast outperformed uniform smoothing but was indistinguishable from the native forecast. RC17 tests whether our moves improve when the solver uses that mixture on the opponent’s turns throughout the tree, with Fogitos playing either color. The previous forecast is diagnostic evidence only. [Sealed forecast and first continuation studies](../rc13_followup/README.md#defender-reply-model-and-hidden-double-attacks)

## Decision rules

| Stage | Fixed design and decision |
|---|---|
| Qualification | Check the frozen release hashes, the toy game and same-view invariance on both colors, exact flag-off parity on private histories, flag-on activation, both extracted-ZIP seats and 16 games at 45+1. |
| Screen | Candidate and stock RC12c each play 200 games against submitted v10 on matching seeds and colors at 180+2. RC17 needs at least 110 points and a matched gain of at least three percentage points. |
| Confirmation | On fresh seeds each arm plays another 400 games against v10. RC17 must score strictly above 60%, its two-sided seed-paired 95% lower bound must exceed 50%, and its matched gain over RC12c must be positive. Report separately whether the lower bound itself exceeds 60%. |
| Transfer | After confirmation, RC17 and submitted v10 each play 200 games against v9 and 200 against v8 on the same seeds and colors. Report each difference separately. A credible regression blocks a release recommendation. Independent replication is needed for promotion. |

The Linux controller leases at most 40 four-thread lanes. Per-game clocks include the cost of the model. There is one artifact and one fixed setting for the full study. Every stage stops on a worker, forfeit or provenance failure. The original preflight stopped at its synthetic test before playing any games. Its assertion assumed that an optimal pure seed remained pure after a zero-positive-regret update. The existing solver returns to uniform in that case. The second fixture checks that update and the following strict-preference update, retaining the original worker patch. [Original receipt](../../../results/arena-route/rc17-private-reply-20261201-v1/dispatch.json) · [Current protocol](protocol.json) · [Dispatch receipt](../../../results/arena-route/rc17-private-reply-20261201-v2/dispatch.json)

The Linux archive passed the native fixture, six stock-parity decisions and both games from the extracted ZIP. Enabled search created modeled opponent information sets on all six replayed decisions. The archive has SHA-256 `505def11874be8b798ae20f7b2b05f0f6ba93176a64fba2f42f2fee8e172b2d6`. [Exact experiment package](../../../dist/fogitos-v11-rc17-private-reply.zip) · [Linux qualification receipt](../../../results/arena-route/rc17-private-reply-20261201-v2/qualified.json) · [Replay parity and activation](../../../results/arena-route/rc17-private-reply-20261201-v2/mechanism.json)

From the arena-route checkout, read the controller status. During matches the top-level progress file names the stage ledger containing counts, scores and errors.

```sh
python3 benchmarks/arena_route/tools/remote.py 'cd /mnt/md0/jcliu/fow-arena-route/runs/rc17-private-reply-20261201-v2 && cat progress.json'
```
