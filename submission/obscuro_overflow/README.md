# Fogitos reconstructed Obscuro

This is Fogitos' independently implemented version of the search described by Zhang and Sandholm in [General search techniques without common knowledge](https://arxiv.org/abs/2506.01242). A private observation filters the set of compatible boards. If an update exceeds four million distinct boards, the bot keeps a seeded sample of 262,144. It searches up to 256 root worlds and evaluates leaves with Stockfish 14.

The arena runs `bash build.sh` and then `bash run.sh`. The build verifies the exact Linux x86-64 files used for the match against frozen Fogitos v5. Each game gets a fresh seed. To reproduce the seed from a private stderr log, pass `--seed NUMBER` to run.sh. Wall-clock search can vary with machine load.

## Source and rebuild

Build the team bot with `g++ -std=c++17 -O3 -pthread native/obscuro.cpp -o bin/obscuro`. The reference build used GCC 11.4 on Ubuntu 22.04.

Stockfish is the work of the Stockfish developers and is distributed under GPLv3. The source archive under `sources/stockfish14/` contains commit `773dff020968f7a6f590cfd53e8fd89f12e15e36` of [Stockfish](https://github.com/official-stockfish/Stockfish). To rebuild, unpack it, copy the adjacent effective Makefile and NNUE weights into its src directory, then run `make -j2 build ARCH=x86-64 COMP=gcc` there. See STOCKFISH-COPYING.txt and AUTHORS in the source archive.
