# Fogitos Deadline + Reserve RC1

Linux x86-64 reliability checkpoint derived from submitted Fogitos v5 (reconstructed Obscuro). It uses the search worker, standby policy and Stockfish 14 executable from the November 19 Sketch5 evaluation.

Run `bash build.sh` once, then use `bash run.sh` as a bot command with the MIT Fog of War referee. For a repeatable seed and private per-turn diagnostics use `bash run.sh --seed 21 --metrics /tmp/fogitos-white.jsonl`. Each process needs its own metrics file. Normal timed search varies with host scheduling.

The supervisor prepares a legal standby reply every turn, pauses a late worker and resumes private-history updates on later turns. When more than four million boards are compatible, the worker retains 262,144 active boards and a disjoint sample of the next 262,144 for recovery. Search uses up to 256 roots.

Across eleven archived losses it won three and drew one. In 50 fresh games against submitted v5 it scored 27 points with zero forfeits. These matches justify preserving it as a reliability checkpoint. A general strength advantage remains uncertain.

To rebuild the team worker, run `g++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain`. The source, Stockfish's effective Makefile, network weights, license and corresponding source archive are included. The Stockfish 14 source commit is `773dff020968f7a6f590cfd53e8fd89f12e15e36`. Unpack its archive, copy the supplied Makefile and weights into its src directory and run `make -j2 build ARCH=x86-64 COMP=gcc`.
