# RC22 leverage-directed forks

The reference game uses stock RC12c against submitted v10, once in each color for each of 32 fresh seeds. Both bots play from the normal initial board at 180+2. The private audit runs on the RC12c seat. The protocol fixes the target, equal-work comparator, seed schedule and estimator before play.

On a qualifying decision, two research copies inherit the same completed search. Both receive two whole opponent reply menus and eight complete solver iterations. One copy can target the missing reply most capable of changing the utility order of the top two moves. The other uses ordinary expansion. Missing work keeps the stock action. Both forked copies make their final choice with the usual safety and move-selection code.

For every decision where at least two of stock, targeted and independent choose different moves, the runner saves the parent and plays each distinct move to the end on each of four shared seed pairs. The original game then continues using ordinary stock play. All forks share the larger elapsed work charge. Both players inherit their own private histories, search state and clocks.

From the repository root, use the following commands for readback.

```sh
python3 -B benchmarks/arena_route/rc22_leverage_forks/fetch22.py
python3 -B benchmarks/arena_route/rc22_leverage_forks/fetch22.py --archive
```

The second command requires a completed or failed run. On completion it regrades each sealed parent and makes an independent referee replay. The archived run lives under `results/arena-route/rc22-leverage-forks-20261202-v1`. Its `manifest.json` pins the remote inputs. The standalone release and its parity checks are under `rc22-leverage-package-20261202-v1`.

The primary outcome uses the first targeted-versus-independent disagreement in each game and four terminal point differences. A game with no disagreement contributes zero. The uncertainty interval resamples all 32 two-color families. The separate targeted-versus-stock contrast uses its own first disagreement. Extra decisions are available for replay and descriptive totals.
