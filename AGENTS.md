# Working on Fogitos

Start with [the repository guide](README.md), [the development instructions](docs/development.md), and the protocol for the study you intend to change.

- Arena version numbers follow submission order. Use the [release index](releases/README.md) to identify an exact build. Record a new study or release under its own identifier and preserve frozen files, seeds, negative results, and earlier receipts.
- Decisions receive the player's own observations and legal moves. Full-board replay data is for offline evaluation. Group related openings, trajectories, and continuations together when splitting data.
- Keep historical runners idle during repository maintenance. Several launch work automatically or advance through experiment gates. Use the local static audit for documentation and archive checks.
- Keep tokens, private arena stderr, SSH control sockets, host credentials, and local environment files out of Git and release assets.
- For new matches, check current user instructions, job ownership and resource allocation. The [historical worker notes](docs/history/research-worker-through-november.md) record the policies and results that applied to past runs.
