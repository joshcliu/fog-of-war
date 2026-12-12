# Fogitos v11 RC21 production evaluation

RC21 builds from frozen, castling-fixed RC12c. At a search decision with a witnessed opponent history, it compares the same opponent reply after its preferred move and its leading alternative. It can spend two whole menu expansions and eight solver updates on that comparison. The ordinary move selector then uses the updated search. The arena launcher enables the paired mode through `FOW_RC21_MODE=paired`. Select `off` to reproduce the stock code path.

The Linux qualification runs the native work fixture, compares six deterministic decisions with RC12c for move, strategy, iterations, expansions and belief count, and checks the extracted ZIP and its arena protocol as both colors. The qualified package is a research candidate.

The independent diagnostic forks the first disagreement between paired and ordinary work from a common position, with four matched continuations. A positive family-paired lower bound on terminal point gain and improved reply coverage admit RC21 to full matches. All 64 prospective origins count. Each strength panel then plays stock RC12c and RC21 against submitted v10 from matched seeds in both colors. The precise thresholds, resource limits and clocks are in [the release protocol](protocol.json).

From this repository, `python3 benchmarks/arena_route/rc21_release/fetch.py` reads the existing detached job. Add `--package` to retrieve the exact Linux-qualified archive into `dist/` and verify its SHA-256. The dispatch receipt and completed ledgers live in [the result directory](../../../results/arena-route/rc21-paired-expansion-field-20261202-v1/).
