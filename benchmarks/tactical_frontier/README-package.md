# Fogitos Tactical Frontier RC1

This Linux x86-64 CPython 3.14 player starts with the Live Belief RC1 checkpoint. Run `./run.sh` using the MIT Fog of War referee. It reads the standard game protocol on stdin and writes moves to stdout.

Within the native multiworld search it can spend every fourth available expansion on the continuation of a plausible capture or promotion in the same sampled world. The full legal reply list participates in the normal equilibrium and Stockfish updates. Each private decision records the number of opportunities and actual redirections under `tacticalFrontier`. Set `FOGITOS_FRONTIER_DISABLED=1` for a feature-disabled control. The archive is an experimental checkpoint. Its package manifest records the tested parent hash.
