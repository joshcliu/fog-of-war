# Fogitos v3 — Combined Correctness Repair

Frozen Misty Idle Budget plus first-information-set regret initialization,
counterfactual opponent-reach weighting, and private own-castling history.
These are exactly the combined candidate from the November 4 Linux study.
Timing, evaluator, belief capacity, root count and safety guards are unchanged.

Run `./run.sh` on Linux amd64 with CPython 3.14. Dependencies and Stockfish
are included; no build or network access is needed. The launcher uses Python
isolated mode, disables process THP when supported, and writes diagnostics
to a fresh temporary folder. Standard output is reserved for the game protocol.

The partial comparison was 12 wins / 6 losses against frozen Idle Budget,
with six games unplayed after host admission expired. This is promising,
not a completed strength screen or an independently confirmed improvement.

See package-manifest.json for exact identities and NOTICES.md for attribution.
Arena version numbers are assigned by the service on upload; this is the local
Fogitos v3 release label. Packaging alone does not activate a bot.
