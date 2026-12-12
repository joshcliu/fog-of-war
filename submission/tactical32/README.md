# Fogitos Tactical 32

This Linux x86-64 submission runs reconstructed Obscuro with carried search, a standby move, and 32 private search roots. Two frozen CPU networks weight compatible boards. The sampler can exchange up to four roots to cover additional immediate king-capture replies.

The course runtime supplies Python 3 and NumPy. The scorer starts before the bot announces readiness. Model weights, the native engine and Stockfish 14 are included. The bot reads the course protocol on stdin and returns moves on stdout.

Run `bash build.sh` to verify the payload, then `./run.sh`. For a reproducible seed and a local per-turn log, use `./run.sh --seed 42 --metrics /tmp/fogitos-turns.jsonl`. The default match uses the referee clock and a fresh seed.

Native player sources are under `native/`. The native engine can be rebuilt on Linux with `c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain`. The package includes Stockfish's corresponding sources, evaluator network, build file, and license. Stockfish is distributed under GPLv3.
