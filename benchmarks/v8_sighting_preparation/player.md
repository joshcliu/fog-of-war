# Fogitos v8 Sighting and Preparation RC1

This research candidate preserves submitted v7’s tactical 32-root sampler, carried search tree, reserve belief, legal standby and Stockfish 14 evaluator. Its faster exact belief update filters incompatible successors. During its ordinary search window, one worker examines what seeing a candidate move would tell the defender. After choosing its move, the player may spend up to another 0.4 seconds preparing branches for its next private observation when its remaining clock permits. Prepared nodes can return through the native carried tree.

On Linux x86-64 with Python 3 and NumPy, run `bash build.sh` to verify the archive, then `./run.sh`. Input and output use the arena protocol. For a reproducible seed and a private move log, use `./run.sh --seed 42 --metrics /tmp/fogitos-turns.jsonl`.

The archive contains the CPU models and native sources. To rebuild the worker separately, use `c++ -O3 -std=c++17 -pthread native/brain.cpp -o /tmp/fogitos-brain`. Stockfish’s corresponding source, network, build file and GPLv3 license are included. The candidate manifest identifies the submitted parent, Linux binary and enabled settings.
