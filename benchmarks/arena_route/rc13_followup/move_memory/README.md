# Can recent opponent moves improve a reply forecast?

Knowing which piece the opponent just moved helped predict the next move, especially a return to its previous square. The frozen predictor failed its qualification on unseen openings. It stays outside RC13.

We reconstructed the submitted opponent's private observations in 888 development games, fit on 33,049 decisions and validated on 6,588. Top-choice accuracy rose from 21.4% with the calibrated private move table to 24.7% when the last two own actions were available. The observed reversal frequency was 9.1%. The control assigned reversals 3.5% probability and the memory model assigned them 9.6%. We froze the two fits before extracting the 400 RC12 field games. Each input used the mover's private square view, legal actions and two prior own moves. Our live bot would need to track those opponent actions as hypotheses.

| Opponent | Full test games | Decisions | Top-choice accuracy, control → memory | Novel opening pairs | Relative log-loss gain on novel pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Submitted v10 | 200 | 9,810 | 20.2% → 23.5% | 3 | 0.74% |
| Submitted v9 | 100 | 4,385 | 20.3% → 23.2% | 3 | 2.74% |
| Submitted v8 | 100 | 4,055 | 22.5% → 26.8% | 4 | 5.37% |

The predeclared minimum was 20 clean novel opening pairs per opponent and at least 1% lower log loss against v10. The 400 recorded games included only ten eligible pairs altogether. A pair had to keep both colors, and neither first-eight-ply sequence could have appeared in development. The 304 eligible v10 decisions had a mean log-loss improvement of 0.020 nats. The three-pair interval gives very little information about transfer. These are move-prediction scores. No games were played with the model.

The full test, split inventories, coefficients, and archive hashes are saved in the [study directory](../../../../results/arena-route/rc13-opponent-move-memory-20261130-v1). To reproduce, extract the native directory and policy table from the RC13 package named in `provenance.json`. Compile `export.cpp` with C++17, `-O3 -pthread`, and the extracted native include directory. Run `dataset.py development ARCHIVE EXPORTER TABLE NEW_DEV_DIRECTORY`, then `model.py fit DEV_DIRECTORY NEW_LOCK`. Run `dataset.py test HELDOUT_ARCHIVE EXPORTER TABLE NEW_TEST_DIRECTORY LOCK` and finally `model.py test TEST_DIRECTORY LOCK NEW_RESULT`. Use one numerical-library thread and the same exporter binary for both stages. NumPy and SciPy are needed for the fit.
