# Hidden Mobility field candidate

This is an experimental Linux x86-64 player forked from submitted Fogitos v7. The included brain is the exact executable frozen before the held-out evaluation. The archive builder reuses the parent's fog model, supervisor, Stockfish, runtime and notices. Supply the original `fogitos-v7-tactical32.zip` with SHA-256 `c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258`.

From the root of this worktree, assemble the player with Python 3.

```sh
python3 benchmarks/v7_hidden_mobility/package.py /path/to/fogitos-v7-tactical32.zip submission/v7-hidden-mobility /tmp/hidden-mobility.zip
```

The reproducible research ZIP has SHA-256 `e744f2271ef6369aec5dcd124fc15c868e4bbf97cd8df798fba6b1bf562f624a`. Extract it into an empty directory on Linux x86-64 and use its `run.sh` over the course protocol, just like the parent. Its launcher enables the challenger explicitly. Source and binary identities are in `build.json`. To compile the native source independently use `c++ -std=c++17 -O3 -pthread sources/brain.cpp -o brain-rebuilt` from this directory. Compiler and target differences can change the resulting binary.

The research comparison uses the pinned field protocol alongside the full course research checkout and frozen opponent archives. See the [research report](../../docs/v7-hidden-mobility.md) for the field, opening assignments and results.
