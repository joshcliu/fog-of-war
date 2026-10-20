"""Compare exact fixed-tree work, then serial searches on the same private history.

The second comparison is an end-to-end diagnostic: C++ and Python use different
random generators, so equal round/root settings do not imply identical trees.
Neither implementation receives hidden FENs or opponent moves.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'agent'), str(ROOT/'vendor/mit-starter'), str(ROOT/'tests')]
import chess
from reference.bot import ReferenceAgent
from reference.search import cfr_pass, value
from test_reference import kuhn
from test_cpp import cfr_fixture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('replay', type=Path)
    parser.add_argument('--color', choices=['white', 'black'], default='black')
    parser.add_argument('--turns', type=int, default=8)
    parser.add_argument('--worlds', type=int, default=256)
    parser.add_argument('--rounds', type=int, default=20)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.replay.read_text())
    side = args.color == 'white'
    selected = []
    decisions = 0
    commands = [f'{int(side)} {args.rounds} {args.worlds} 1']
    for frame in data['frames'][:-1]:
        view = frame[args.color]
        our_turn = (frame['ply'] % 2 == 0) == side
        own = data['frames'][frame['ply']+1]['move'] if our_turn else None
        selected.append({'view': view, 'ownMove': own})
        commands.append('observe ' + view)
        if own:
            commands += ['solve', 'move ' + own]
            decisions += 1
            if decisions == args.turns:
                break
    bot = ReferenceAgent(side, seed=1, worlds=args.worlds, rounds=args.rounds, parallel=False)
    python_turns = []
    started = time.perf_counter()
    try:
        for event in selected:
            bot.observe(event['view'])
            if event['ownMove']:
                move = bot.choose(180.)
                python_turns.append({'move': move.uci(), **bot.last_metrics})
                bot.record_move(chess.Move.from_uci(event['ownMove']))
    finally:
        bot.close()
    python_elapsed = time.perf_counter()-started
    started = time.perf_counter()
    cpp = subprocess.run([str(ROOT/'reference/assets/obscuro'), '--probe', 'replay'],
                         input='\n'.join(commands)+'\n', text=True, capture_output=True, timeout=180)
    cpp_elapsed = time.perf_counter()-started
    if cpp.returncode:
        raise RuntimeError(cpp.stderr)
    cpp_turns = [json.loads(line) for line in cpp.stdout.splitlines()]
    if len(cpp_turns) != len(python_turns):
        raise RuntimeError('Replay did not finish')

    roots, infos = kuhn()
    fixture = cfr_fixture(roots, infos.values(), 6000)
    started = time.perf_counter()
    for _ in range(6000):
        cfr_pass(roots, True, True); cfr_pass(roots, False, True)
    py_cfr = time.perf_counter()-started
    started = time.perf_counter()
    fixed = subprocess.run([str(ROOT/'reference/assets/obscuro'), '--probe', 'cfr'],
                           input=fixture, text=True, capture_output=True, check=True)
    cpp_cfr = time.perf_counter()-started
    fixed_result = json.loads(fixed.stdout)
    source_files = [p for folder in ('native', 'reference', 'research') for p in (ROOT/folder).glob('*')
                    if p.suffix in ('.cpp', '.hpp', '.py')]
    summary = {
        'samePrivateHistory': {'decisions': len(cpp_turns),
            'pythonSearchSeconds': sum(t['searchSeconds'] for t in python_turns),
            'cppSearchSeconds': sum(t['searchSeconds'] for t in cpp_turns),
            'pythonBeliefSeconds': sum(t['beliefSeconds'] for t in python_turns),
            'cppBeliefSeconds': sum(t['beliefSeconds'] for t in cpp_turns),
            'pythonExpansions': sum(t['expansions'] for t in python_turns),
            'cppExpansions': sum(t['expansions'] for t in cpp_turns),
            'positionCountsMatch': all(p['positions']==c['positions'] for p,c in zip(python_turns,cpp_turns)),
            'pythonElapsedSeconds': python_elapsed, 'cppElapsedSeconds': cpp_elapsed,
            'qualification': 'Same rounds, root target and observations; different RNGs and trees. '
                'Elapsed Python excludes engine startup; C++ includes it. Search timings exclude belief updates.'},
        'sameFixedTree': {'alternatingPassPairs': 6000, 'pythonSeconds': py_cfr, 'cppSeconds': cpp_cfr,
            'pythonValue': sum(p*value(n) for n,p in roots), 'cppValue': fixed_result['value'],
            'qualification': 'Identical Kuhn tree, initial policy and traversal count. C++ includes process startup.'},
    }
    report = {'config': {**vars(args), 'replay': str(args.replay), 'output': str(args.output)},
              'summary': summary, 'privateHistory': selected, 'pythonTurns': python_turns, 'cppTurns': cpp_turns,
              'fixedTreeResult': fixed_result,
              'sourceSha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files},
              'binarySha256': hashlib.sha256((ROOT/'reference/assets/obscuro').read_bytes()).hexdigest(),
              'engineSha256': hashlib.sha256((ROOT/'reference/assets/stockfish14').read_bytes()).hexdigest()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
