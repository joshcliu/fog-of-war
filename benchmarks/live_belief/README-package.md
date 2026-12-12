# Fogitos Live Belief RC1

Fogitos Live Belief RC1 consumes the same private observations and own move history as Fogitos v5. For each possible history, its belief enumerator checks whether the next player could already take the king. Receiving the next real move request establishes that the game survived those earlier positions. The enumerator removes impossible histories before they produce descendants. The remaining positions go to the existing Fogitos v5 search, evaluator and clock manager.

Run `./run.sh` on arena-compatible x86-64 Linux with CPython 3.14, preserving file permissions on extraction. Stockfish and Python dependencies are bundled. The launcher accepts `--seed INTEGER` and `--metrics PATH`. Each diagnostic row records native exclusions since the last move request and cumulative totals. Source, engine and dependency licenses accompany the archive. This research build is evaluated in a separate release comparison.
