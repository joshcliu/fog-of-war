# Play against the experimental bot

Open http://127.0.0.1:7981/ while the play server is running. Choose White or
Black, then practice (human untimed) or180+2. Click a piece and a highlighted
destination; promotions offer all four pieces. Opponent moves stay concealed,
and the full final position/replay becomes available only after the game.

This uses the official MIT referee's Fog of War movement, observations and
terminal conditions. There is no orthodox check restriction. A king becoming
capturable ends the game. The native bot receives only its own observation at
each position, never the referee board.

The user explicitly authorized this local Mac exception on October27 while
the independent Sketch5 screen runs. The candidate has4096modeled particles,
up-to4096clock-scaled roots, checked auxiliary recovery and anytime search.
Its sources are copied unchanged from the validated Linux candidate. Different
hardware and binary mean a casual game is not benchmark strength evidence.
The Mac engine is the previously installed Stockfish14 build; hashes live in
results/casual-play-mac-2026-10-27/manifest.json.

To restart after the server has been stopped, from the repository:

```sh
.venv/bin/python scripts/play.py \
  --binary results/casual-play-mac-2026-10-27/obscuro \
  --engine reference/assets/stockfish14
```

The server binds only127.0.0.1and owns the laptop compute lock. It permits one
active game, blocks stale/illegal move submissions, and preserves finished
replays under results/casual-human-games. Refreshing the page keeps the active
game; restarting the server ends it. Runtime PID/log are recorded in the Mac
build directory. Do not start a duplicate server or kill a user game without
their request. The research/scouting automations stay paused.

Validation: native forced-deadline tests and seven human-adapter tests passed.
Browser smoke test exercised a real e2-e4 / bot reply, fog visibility, concealed
opponent history, resignation and post-game board reveal. No hidden positions
are sent to the browser before the game ends. Source and benchmark defaults
remain unchanged.
