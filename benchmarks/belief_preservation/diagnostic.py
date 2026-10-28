"""Fresh short private streams, independently checked using Python referee rules.

This is an engineering diagnostic, not an efficacy or strength experiment.
Truth stays in the outer generator/auditor; C++ receives only private events.
"""
from collections import Counter
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'agent'), str(ROOT/'vendor/mit-starter'), str(ROOT/'benchmarks')]
from referee import FowBoard, fow_moves, observation, outcome, position_key, make_frame
from reference.belief import ExactBelief, key, survived
from sketch5_parallel import save, sha, run_logged
from belief_preservation.audit import eligible


def generate(seed, plies):
    rng = random.Random(seed)
    board = FowBoard()
    frames = [make_frame(board, [180, 180])]
    frames[-1]['fen'] = board.fen(en_passant='fen', promoted=True)
    counts = Counter({position_key(board): 1})
    for _ in range(plies):
        if outcome(board, counts):
            break
        safe = []
        for move in fow_moves(board):
            child = board.copy(stack=False)
            child.push(move)
            if survived(child, board.turn):
                safe.append(move)
        if not safe:
            break
        move = rng.choice(sorted(safe, key=lambda m: m.uci()))
        board.push(move)
        counts[position_key(board)] += 1
        frames.append(make_frame(board, [180, 180], move.uci()))
        frames[-1]['fen'] = board.fen(en_passant='fen', promoted=True)
    return {'seed': seed, 'purpose': 'safe randomized diagnostic histories; not bot strength', 'frames': frames}


def run(out, plan, fd):
    reports = {mode: dict(complete=False, cases=0, decisions=0, published=0, capacityStalls=0,
                         errors=[], strengthEvidence=False) for mode in ('exact', 'backlog')}
    rows_manifest = []
    for seed in plan['diagnostic']['seeds']:
        replay = generate(seed, plan['diagnostic']['plies'])
        source = out/'diagnostic'/f'{seed}.json'
        save(source, replay)
        for color in ('white', 'black'):
            side = color == 'white'
            oracle = ExactBelief(side, capacity=200000)
            lines = [str(int(side))]
            expected = []
            for index, frame in enumerate(replay['frames'][:-1]):
                view = frame[color]
                lines.append('observe ' + view)
                oracle.observe(view)
                if (frame['ply'] % 2 == 0) == side:
                    lines.append('solve')
                    expected.append((set(oracle.positions), frame))
                    move = replay['frames'][index+1]['move']
                    lines.append('move ' + move)
                    import chess
                    oracle.record_move(chess.Move.from_uci(move))
            for mode, code in [('exact', 1), ('backlog', 2)]:
                folder = out/'diagnostic'/f'{seed}-{color}-{mode}'
                execution = run_logged([out/'preflight/preservation-probe', code,
                                        plan['diagnostic']['sliceSeconds']], folder, 0,
                                       input_text='\n'.join(lines)+'\n', slot_fd=fd, timeout=120)
                if execution['returncode']:
                    raise ValueError('Private diagnostic process failed; preserve, no reroll')
                actual = [json.loads(line) for line in (folder/'stdout.txt').read_text().splitlines()]
                if len(actual) != len(expected):
                    raise ValueError('Incomplete private replay')
                report = reports[mode]
                report['cases'] += 1
                for row, (truth_set, frame) in zip(actual, expected):
                    report['decisions'] += 1
                    report['capacityStalls'] += bool(row['preservationCapacityBlocked'])
                    if row['preservationProvenEmpty']:
                        raise ValueError('Valid private history declared empty')
                    if row['preservationSeconds'] > plan['diagnostic']['sliceSeconds'] + .15:
                        report['errors'].append([seed, color, frame['ply'], 'belief deadline overspend'])
                    if row['preservationPublished']:
                        report['published'] += 1
                        states = {key(FowBoard(fen)) for fen in row['states']}
                        if not states or not states <= truth_set:
                            raise ValueError('Current boards violate complete private history')
                        if mode == 'exact' and (states != truth_set or not row['preservationComplete']):
                            raise ValueError('Exact arm discarded possible boards')
                        if len(states) != len(row['states']):
                            raise ValueError('Duplicate endpoint boards')
                        actual_legal = {m.uci() for m in fow_moves(FowBoard(frame['fen']))}
                        if actual_legal != set(row['legal']):
                            raise ValueError('Candidate legal set differs from official referee')
                rows_manifest.append({'source': str(source.relative_to(ROOT)), 'sourceSha256': sha(source),
                                      'mode': mode, 'color': color, 'execution': execution})
                save(out/'diagnostic-progress.json', reports)
    for report in reports.values():
        report['complete'] = True
        report['passesGate'] = eligible(report)
    save(out/'diagnostic-summary.json', {'arms': reports, 'cases': rows_manifest,
                                        'interpretation': 'Engineering only; no strength claim'})
    return reports


if __name__ == '__main__':
    run(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), int(sys.argv[3]))
