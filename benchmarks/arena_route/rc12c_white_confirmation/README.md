# Fogitos v11-RC16 White vs frozen v10

The overnight study suggested a color-specific effect after the results were available. With both changes, White scored 81.5/128 against v10. Stock RC12c scored 71.5/128. RC16 tests that observation prospectively. On White it halves four Stockfish coefficients used to weight opponent moves and guarantees 32 of 128 fresh boards to the heaviest positions, leaving 96 slots for weighted sampling. On Black it uses stock RC12c.

The submitted-format package reads the seat from the official game header before either native worker starts. It logs the effective settings and seed for that seat. Its search executable, Stockfish, and model bytes match RC12c. The study validates both seats’ private settings in every replay.

There are 384 independent seed blocks. In each, both stock RC12c and RC16 play frozen v10 once in each color, at 180+2 from the normal starting position. This gives 384 matched White comparisons and 1,536 strength games. Sixteen separate 45+1 games test reliability. Two-sided 95% intervals resample whole seed blocks. The primary effect is the difference in White points against stock. A second estimate asks whether RC16 scores above 50% against v10 across both colors. The prior 60% performance target is reported separately. The older discovery games do not contribute to either estimate.

[Registered protocol](protocol.json) · [Matched estimator](estimate.py) · [Linux ZIP](../../../dist/fogitos-v11-rc16-white.zip) · [SHA-256](../../../dist/fogitos-v11-rc16-white.zip.sha256) · [Verified package receipt](../../../results/arena-route/rc12c-white-belief-confirmation-20261201-v1/preflight.json)

To check the detached run from this checkout:

```sh
python3 benchmarks/arena_route/tools/remote.py 'cat /mnt/md0/jcliu/fow-arena-route/runs/rc12c-white-belief-confirmation-20261201-v1/progress.json'
```

The same directory holds the final `decision.json`, or `error.json` if a worker or integrity failure interrupted the study.
