#!/usr/bin/env python3
"""Play a paired study on this Mac with the course referee: one candidate arm against an opponent package.

  local_match.py --package PKG --opponent PKG --arm NAME [--env KEY=VALUE ...] --pairs N --first-seed S
                 --out DIR [--base 60 --increment 1 --jobs 2]

Pair p plays both colours with candidate seed S+p and opponent seed S+1000000+p. Results go to DIR/rows.jsonl
and DIR/games/<arm>-<pair>-<colour>.json.gz in the layout of the Sketch5 studies, so analysis/study_score.py,
study_sides.py and opening_scores.py read them. Finished games are skipped on a rerun. Local results are a
separate platform: never pool them with Sketch5 scores. Packages built for Linux do not start here; use a
package assembled from a local build (fast_eval/build_stockfish.py with ARCH apple-silicon, fast_eval/prepare.py,
release/package.py) with the Linux-only start-up step in launch.py skipped.
"""
import argparse
import concurrent.futures
import gzip
import json
import os
import sys
import threading
import time
from pathlib import Path

MAIN = Path(__file__).resolve().parents[4] / 'fog-of-war'
sys.path.insert(0, str(MAIN / 'vendor/mit-starter'))
from referee import run_match  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--package', required=True)
    parser.add_argument('--opponent', required=True)
    parser.add_argument('--arm', required=True)
    parser.add_argument('--env', action='append', default=[])
    parser.add_argument('--pairs', type=int, required=True)
    parser.add_argument('--first-seed', type=int, required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--base', type=float, default=60.)
    parser.add_argument('--increment', type=float, default=1.)
    parser.add_argument('--jobs', type=int, default=2)
    a = parser.parse_args()
    os.environ['PATH'] = str(MAIN / '.venv/bin') + ':' + os.environ['PATH']
    out = Path(a.out)
    (out / 'games').mkdir(parents=True, exist_ok=True)
    rows_path = out / 'rows.jsonl'
    done = set()
    if rows_path.exists():
        for line in rows_path.open():
            r = json.loads(line)
            done.add((r['arm'], r['pair'], r['color']))
    lock = threading.Lock()

    def play(pair, color):
        candidate = ['env', *a.env, 'bash', a.package + '/run.sh', '--seed', str(a.first_seed + pair)]
        opponent = ['bash', a.opponent + '/run.sh', '--seed', str(a.first_seed + 1000000 + pair)]
        white, black = (candidate, opponent) if color == 'white' else (opponent, candidate)
        started = time.time()
        r = run_match(white, black, base=a.base, increment=a.increment, max_plies=1000,
                      white_name=a.arm if color == 'white' else 'opponent', black_name=a.arm if color == 'black' else 'opponent')
        points = .5 if r['result'] == '1/2-1/2' else float((r['result'] == '1-0') == (color == 'white'))
        clocks = r['frames'][-1].get('clocks') or [0, 0]
        failed = r.get('failedSide')
        row = dict(arm=a.arm, pair=pair, color=color, points=points, result=r['result'], reason=r['reason'], plies=len(r['frames']) - 1,
                   candidateClock=clocks[0 if color == 'white' else 1], opponentClock=clocks[1 if color == 'white' else 0],
                   failedSide=None if failed is None else ('candidate' if failed == color else 'opponent'),
                   candidateSeed=a.first_seed + pair, opponentSeed=a.first_seed + 1000000 + pair, seconds=round(time.time() - started, 1))
        with gzip.open(out / 'games' / f'{a.arm}-{pair:03d}-{color}.json.gz', 'wt') as handle:
            json.dump(dict(white=r.get('white'), black=r.get('black'), result=r['result'], reason=r['reason'], frames=r['frames']), handle)
        with lock:
            with rows_path.open('a') as handle:
                handle.write(json.dumps(row) + '\n')
        return row

    todo = [(p, c) for p in range(a.pairs) for c in ('white', 'black') if (a.arm, p, c) not in done]
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
        for row in pool.map(lambda pc: play(*pc), todo):
            print(f"{row['arm']} pair {row['pair']} {row['color']}: {row['points']} {row['reason']} in {row['plies']} plies, {row['seconds']} s", flush=True)
    print('finished', flush=True)


if __name__ == '__main__':
    main()
