# Fogitos v15 hidden-defender audit

14 top-20 arena games, 118 non-king captures on occupied squares and 45 immediate recaptures by a piece whose origin was hidden. 5 cost at least two material points after an immediate takeback.

The actual reply was expanded in 45 of 45 hidden recaptures on the first pass. Across the costly positions it was expanded in 15 of 15 reconstructions. The reconstructed bot repeated the arena capture in 9 of those reconstructions.

Each row below replays the recorded Fogitos private history up to the capture. The full belief is the pool of compatible boards that v15 retained on that decision. A matching board must allow the actual piece to recapture from the actual square. The search columns count only roots compatible with the current observation history. An expanded reply has an explicit child in that root's search tree. Weight is normalized within the corresponding pool or search roots.

| Game | Ply | Seed index | Move / reply | Belief boards | Belief weight | Search roots | Root weight | Roots with reply expanded | Replay choice |
|---|---:|---:|---|---:|---:|---:|---:|---:|---|
| [Farsight](https://www.mit.edu/~6.7980/fow/?tab=arena&game=9kguktp6) | 42 | 0 | c6e5 / e1e5 | 59/2280 | 9.6% | 7/128 | 9.41% | 7 | h7h5 (search) |
| [Farsight](https://www.mit.edu/~6.7980/fow/?tab=arena&game=9kguktp6) | 42 | 1 | c6e5 / e1e5 | 59/2280 | 10.4% | 7/128 | 8.08% | 6 | d8e8 (search) |
| [Farsight](https://www.mit.edu/~6.7980/fow/?tab=arena&game=9kguktp6) | 42 | 2 | c6e5 / e1e5 | 59/2280 | 10.2% | 7/128 | 9.07% | 6 | c5c4 (search) |
| [Foggy Fischer](https://www.mit.edu/~6.7980/fow/?tab=arena&game=fks4sa2y) | 46 | 0 | b6c4 / f1c4 | 12/608 | 0.348% | 1/128 | 0.271% | 1 | b6c4 (search) |
| [Foggy Fischer](https://www.mit.edu/~6.7980/fow/?tab=arena&game=fks4sa2y) | 46 | 1 | b6c4 / f1c4 | 12/608 | 0.3% | 1/128 | 0.0695% | 1 | b6c4 (search) |
| [Foggy Fischer](https://www.mit.edu/~6.7980/fow/?tab=arena&game=fks4sa2y) | 46 | 2 | b6c4 / f1c4 | 12/608 | 0.242% | 2/128 | 0.276% | 2 | b6c4 (search) |
| [Foggy Fischer](https://www.mit.edu/~6.7980/fow/?tab=arena&game=fks4sa2y) | 50 | 0 | d8d5 / c4d5 | 15/36 | 2.01% | 15/36 | 2.01% | 15 | c5f2 (search) |
| [Foggy Fischer](https://www.mit.edu/~6.7980/fow/?tab=arena&game=fks4sa2y) | 50 | 1 | d8d5 / c4d5 | 15/36 | 1.69% | 15/36 | 1.69% | 15 | c5f2 (search) |
| [Foggy Fischer](https://www.mit.edu/~6.7980/fow/?tab=arena&game=fks4sa2y) | 50 | 2 | d8d5 / c4d5 | 15/36 | 1.31% | 15/36 | 1.31% | 15 | c5f2 (search) |
| [ResBot](https://www.mit.edu/~6.7980/fow/?tab=arena&game=ukjcc578) | 7 | 0 | f1b5 / d7b5 | 1/14 | 0.747% | 1/14 | 0.747% | 1 | f1b5 (search) |
| [ResBot](https://www.mit.edu/~6.7980/fow/?tab=arena&game=ukjcc578) | 7 | 1 | f1b5 / d7b5 | 1/14 | 0.749% | 1/14 | 0.749% | 1 | f1b5 (search) |
| [ResBot](https://www.mit.edu/~6.7980/fow/?tab=arena&game=ukjcc578) | 7 | 2 | f1b5 / d7b5 | 1/14 | 0.746% | 1/14 | 0.746% | 1 | f1b5 (search) |
| [Foggy Fischer](https://www.mit.edu/~6.7980/fow/?tab=arena&game=xf4c4tph) | 75 | 0 | c4a5 / a8a5 | 1717/13429 | 26.3% | 16/128 | 18.4% | 16 | c4a5 (search) |
| [Foggy Fischer](https://www.mit.edu/~6.7980/fow/?tab=arena&game=xf4c4tph) | 75 | 1 | c4a5 / a8a5 | 1721/13347 | 27.4% | 21/128 | 23.5% | 21 | c4a5 (search) |
| [Foggy Fischer](https://www.mit.edu/~6.7980/fow/?tab=arena&game=xf4c4tph) | 75 | 2 | c4a5 / a8a5 | 1717/13413 | 22.6% | 22/128 | 19.1% | 22 | c4a5 (search) |

All 22 scheduled private-history walks completed. In the first reconstruction the final action matched the arena in 99 of 118 captures. Three seeds per costly position show sampling and wall-clock variation. The arena's exact seed and live tree are unavailable in the public replay.

The earlier run outside the package directory was excluded. Each decision in the replacement run required the packaged move table and opening book to be loaded and attached to the belief. The independent grader verified the complete move roster and zero missing-resource errors.

[Full counts and seed records](summary.json) · [Frozen build and model checksums](evidence/audit-hashes.txt)
