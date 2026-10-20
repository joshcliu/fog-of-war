# Fogitos — Fog of War Chess

MIT 6.7980 project workspace. Our research direction is to extend ideas from
[Obscuro](https://arxiv.org/abs/2506.01242) with opponent modeling, adaptive search
allocation, and eventually learned evaluation through self-play.

**Current state:** a working development environment and the official MIT random
starter behind our entry point. Belief tracking, subgame solving, opponent models,
and neural evaluation are not implemented yet. This repository does not contain
the Obscuro authors' implementation.

## Start here

Requires Python 3.14, [uv](https://docs.astral.sh/uv/), Bash and Make.

```sh
make setup
make check                 # upstream tests, games in both colors, submission ZIP
.venv/bin/python scripts/match.py --pairs 10 --seed 10
```

`make match` runs our agent against the course's capture-preferring baseline at
180 seconds + 2 seconds per move. Seeds and colors are paired; summaries record
the Git commit, working-tree state, time control, outcomes and protocol failures.
Replays and summaries go into ignored `results/` directories. Local matches run
trusted processes without the arena's CPU/memory sandbox.

```sh
make package               # dist/fogitos.zip; run.sh is at the ZIP root
bash run.sh --seed 1       # persistent stdin/stdout agent, waits for referee input
.venv/bin/python scripts/replay.py data/replays/2z9k6skx.json --ply 174 --view white
```

The package script uses an explicit file allowlist. Add new agent modules and
weights to that list as the implementation grows. It never uploads or activates
a bot. Arena activation is a separate step on the
[submission page](https://www.mit.edu/~6.7980/fow/?tab=submit).

## Layout

- `agent/bot.py`: our agent entry point; currently the uniform random policy.
- `vendor/mit-starter/`: unmodified official referee, move generator, tests and examples.
- `scripts/`: paired matches, packaging and replay inspection.
- `docs/`: development plan, replay observations, starter provenance and validation.
- `data/replays/`, `results/`, `dist/`: local artifacts, excluded from Git.

## Protocol and rules that matter

Read `fow` and the color/time-control header, then flush `ready` within 15 seconds.
Both players receive a 64-character observation before every ply. Only respond
with `move <uci>` after a numeric clock prompt. Debug output goes to stderr.

Unknown (`?`) squares are not empty squares. A legal move can still lose immediately
if it leaves our king capturable. The opponent's last move is not announced;
track observation history, castling rights and en passant. The starter's
`ObservationTracker` handles own rights and en passant, but does not maintain
beliefs about hidden enemy positions.

The arena uses Linux amd64, Python 3.14.8, 4 GiB per bot, and two physical CPU
cores/four threads shared by both bots. The opponent is paused during our turn.
Builds and games have no network. See the vendored
[starter guide](vendor/mit-starter/README.md) for the full limits.

## Team access

Team name: **Fogitos**. The team token is in the October 4 email from Gabriele
Farina titled **[6.7980] Fog of War registration**. Keep it out of source code,
replays, logs and submission archives. No credential is required for local work.
`.env*` and `.secrets/` are ignored if local credentials become necessary later.

See [the plan](docs/plan.md), [gameplay notes](docs/gameplay.md),
[validation](docs/validation.md), and [AI assistance log](AI_USAGE.md).
