"""Profile fixed-round searches on recorded private histories, without hidden FENs.

Profiling uses serial execution and fixed rounds for repeatability. Its wall
times are diagnostic, not competitive match timing or a C++ speedup estimate.
"""
import argparse
import cProfile
import hashlib
import json
from pathlib import Path
import pstats
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'agent'), str(ROOT/'vendor/mit-starter')]
import chess
from reference.bot import ReferenceAgent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('replay', type=Path)
    parser.add_argument('--color', choices=['white', 'black'], default='black')
    parser.add_argument('--turns', type=int, default=8)
    parser.add_argument('--worlds', type=int, default=256)
    parser.add_argument('--rounds', type=int, default=20)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    replay = json.loads(args.replay.read_text())
    bot = ReferenceAgent(args.color == 'white', worlds=args.worlds, capacity=4_000_000,
                         rounds=args.rounds, parallel=False)
    profiler = cProfile.Profile()
    turns = []
    start = time.perf_counter()
    try:
        for frame in replay['frames']:
            if frame is replay['frames'][-1]:
                break
            bot.observe(frame[args.color])
            if (frame['ply'] % 2 == 0) != (args.color == 'white'):
                continue
            profiler.enable()
            bot.choose()
            profiler.disable()
            turns.append(bot.last_metrics)
            bot.record_move(chess.Move.from_uci(replay['frames'][frame['ply']+1]['move']))
            if len(turns) == args.turns:
                break
    finally:
        profiler.disable()
        bot.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    profiler.dump_stats(str(args.output.with_suffix('.prof')))
    stats = pstats.Stats(profiler)
    entries = []
    for (filename, line, name), (primitive, calls, own, cumulative, _) in stats.stats.items():
        entries.append({'file': filename, 'line': line, 'function': name, 'calls': calls,
                        'selfSeconds': own, 'cumulativeSeconds': cumulative})
    entries.sort(key=lambda r: r['selfSeconds'], reverse=True)
    source_sha = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in [Path(__file__), ROOT/'reference/search.py', ROOT/'reference/evaluator.py']}
    args.output.write_text(json.dumps({
        'config': {**vars(args), 'replay': str(args.replay), 'output': str(args.output)},
        'sourceSha256': source_sha, 'profiledSeconds': stats.total_tt,
        'elapsedSeconds': time.perf_counter()-start, 'turns': turns, 'functions': entries,
    }, indent=2)+'\n')
    stats.sort_stats('tottime').print_stats(20)


if __name__ == '__main__':
    main()
