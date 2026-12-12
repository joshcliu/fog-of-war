#!/usr/bin/env python3
"""Assemble a self-contained release candidate from the patched worker and engine.

  package.py WORKSPACE NAME [WORKER_PACKAGE] [ENGINE_FOLDER] [PAUSE] [SETTINGS_JSON]
      defaults: v7-fast5, sf-fast-sse2, 3, none

SETTINGS_JSON, if given, holds {"defaults": {"FOW_...": "value", ...}, "notes": "README paragraph",
"files": {"path/in/package": "source path"}}: further launcher defaults for this release, the text that
explains them, and extra files to ship (a fitted table, for example).

Writes WORKSPACE/release/NAME/ and WORKSPACE/release/NAME.zip in the same layout as the
submitted v7 archive: run.sh, build.sh, launch.py, player.py, bin/, native/, model/, sources/.
The launcher turns the tree-growth fix, the one-pass engine request and the memory guard on by
default; each can still be overridden through its environment variable.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

LAUNCH = '''"""Start Fogitos {name} under the arena protocol."""
import argparse
import json
import os
from pathlib import Path
import runpy
import secrets
import sys

ROOT = Path(__file__).resolve().parent
# Defaults for this release. Any of them can be overridden from the environment.
DEFAULTS = {{
    "FOW_EXPAND_PAUSE": "{pause}",      # expansion workers get priority on the tree lock
    "FOW_EVAL_COMMAND": "evalmoves",  # one engine pass values every legal move
    "FOW_MAX_NODES": "9000000",       # memory guard: remembered histories plus tree nodes
    "FOW_MAX_RSS_MIB": "2600",        # memory guard: worker resident memory
{extra}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--metrics", help="Optional per-turn JSONL output for local analysis")
    args = parser.parse_args()
    seed = secrets.randbits(63) if args.seed is None else args.seed
    if not 0 <= seed < 2**63:
        parser.error("Expected a nonnegative signed 64-bit seed")
    thp = runpy.run_path(str(ROOT / "thp_policy.py"))["configure"](allow_unsupported=True)
    for key, value in DEFAULTS.items():
        os.environ.setdefault(key, value)
    os.environ.update(
        FOW_TACTICAL32="tactical",
        FOW_STREAMED_SEARCH="0",
        FOW_PRIOR_PYTHON=sys.executable,
        FOW_PRIOR_SCRIPT=str(ROOT / "benchmarks/v6_tactical_sampler/server.py"),
        FOW_PRIOR_MODEL=str(ROOT / "model"),
        OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
    )
    settings = {{key: os.environ[key] for key in DEFAULTS}}
    print(json.dumps(dict(checkpoint="fogitos-{name}", seed=seed, thp=thp, settings=settings)),
          file=sys.stderr, flush=True)
    command = [sys.executable, "-I", "-S", "-B", "-u", str(ROOT / "player.py"),
               "--role", "candidate", "--brain", str(ROOT / "bin/brain"),
               "--engine", str(ROOT / "bin/stockfish14"), "--seed", str(seed), "--rounds", "0"]
    if args.metrics:
        command.extend(["--metrics", args.metrics])
    os.execv(sys.executable, command)


if __name__ == "__main__":
    main()
'''
README = '''# Fogitos {name}

Submitted Fogitos v7 (Tactical 32) with the changes described below. Everything not mentioned,
including the two placement networks and the standby move, is unchanged from v7.

**Tree growth.** In v7 the solver thread re-takes the tree lock as soon as it releases it, and the
two expansion workers need the same lock. Across 1,511 logged one-second searches they made a median
43 attempts between them and the search expanded a median 66 positions. Here the workers announce
that they are waiting, the solver steps aside, and after each pass it stays off the tree for
{pause} times that pass's duration. One-second searches expand a median of about 3,000 positions.

**Engine request.** v7 values the children of a position with `go depth 1` at MultiPV 256, which
re-searches the move list once per move. The bundled Stockfish 14 is rebuilt from the packaged
sources with one added command, `evalmoves`, that runs the same quiescence search once per legal
move. On 600 game positions it returned the same values (median difference 0 centipawns) about
2.75 times faster. The modified files are in `sources/stockfish14/patched/`. Stockfish is GPLv3.

{table}{notes}**Memory guard.** Expansion stops for the rest of a search once remembered observation histories
plus live tree nodes reach 9,000,000, or the worker's resident memory reaches 2,600 MiB.

Run `bash build.sh` to verify the payload, then `./run.sh`. For a reproducible seed and a per-turn
log use `./run.sh --seed 42 --metrics /tmp/fogitos-turns.jsonl`. The defaults in `launch.py` can be
overridden with the environment variables named there.

Native sources are under `native/`; rebuild with
`c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain`.
'''
BUILD = '''#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")"
sha256sum --check SHA256SUMS
chmod +x bin/brain bin/stockfish14 run.sh
'''


def sha(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    work, name = Path(sys.argv[1]).resolve(), sys.argv[2]
    worker = work / (sys.argv[3] if len(sys.argv) > 3 else 'v7-fast5')
    engine = work / (sys.argv[4] if len(sys.argv) > 4 else 'sf-fast-sse2')
    pause = sys.argv[5] if len(sys.argv) > 5 else '3'
    settings = json.loads(Path(sys.argv[6]).read_text()) if len(sys.argv) > 6 else {}
    extra = ''.join(f'    {json.dumps(key)}: {json.dumps(str(value))},\n' for key, value in settings.get('defaults', {}).items())
    notes = settings.get('notes', '').strip()
    notes = notes + '\n\n' if notes else ''
    target = work / 'release' / name
    if target.exists():
        raise SystemExit(f'{target} already exists; refusing to overwrite')
    shutil.copytree(worker, target, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    shutil.copy(engine / 'src/stockfish', target / 'bin/stockfish14')
    for relative, source in settings.get('files', {}).items():      # extra payload, e.g. a fitted table
        (target / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, target / relative)
    patched = target / 'sources/stockfish14/patched'
    patched.mkdir()
    for source in ('search.cpp', 'search.h', 'uci.cpp'):
        shutil.copy(engine / 'src' / source, patched / source)
    (target / 'launch.py').write_text(LAUNCH.format(name=name, pause=pause, extra=extra))
    table = ('**History table.** Remembered observation histories are keyed by a 64-bit hash of their text\n'
             'instead of the text, which cuts that table from millions of entries to a few hundred thousand\n'
             'because its pruning now finishes, and child positions are built before the tree lock is taken.\n\n'
             if 'struct KeyHash' in (target / 'native/search.hpp').read_text() else '')
    (target / 'README.md').write_text(README.format(name=name, pause=pause, table=table, notes=notes))
    (target / 'build.sh').write_text(BUILD)
    (target / 'SHA256SUMS').unlink(missing_ok=True)
    files = sorted(p for p in target.rglob('*') if p.is_file())
    (target / 'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(target)}\n' for p in files))
    archive = target.with_suffix('.zip')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for path in sorted(p for p in target.rglob('*') if p.is_file()):
            info = zipfile.ZipInfo.from_file(path, str(path.relative_to(target)))
            info.external_attr = (path.stat().st_mode & 0xFFFF) << 16
            with open(path, 'rb') as handle:
                bundle.writestr(info, handle.read(), zipfile.ZIP_DEFLATED)
    record = dict(name=name, worker=worker.name, engine=engine.name, pause=pause, files=len(files) + 1,
                  brain=sha(target / 'bin/brain'), stockfish=sha(target / 'bin/stockfish14'),
                  archive=archive.name, archiveBytes=archive.stat().st_size, archiveSha256=sha(archive))
    (target.parent / f'{name}.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
