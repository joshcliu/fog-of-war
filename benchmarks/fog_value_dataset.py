"""Freeze whole-game splits, then extract shared C++ fog features and SF scores.

Only replay truth is used offline. The live evaluator gets search hypotheses.
No move after a row's position, clock, player identity, or outcome enters features.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard

FEATURES = ['sf_logit', 'tempo', 'material', 'pawn_advance', 'king_escapes',
            'king_ring_pressure', 'king_attacked', 'stage_sf', 'stage_tempo',
            'visibility', 'enemy_king_seen', 'hidden_material', 'hidden_majors',
            'hidden_king_ring_pressure']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest_file(path):
    return sha(Path(path).read_bytes())


def split_group(group):
    n = int(sha(('fog-value-v1:' + group).encode())[:12], 16) % 100
    return 'train' if n < 70 else 'validation' if n < 85 else 'test'


def prepare(output, stride):
    if output.exists():
        raise ValueError('Refusing to overwrite a frozen dataset manifest')
    games, excluded, seen = [], Counter(), {}
    for config_path in sorted((ROOT / 'results').glob('*/config.json')):
        directory = config_path.parent
        if not directory.name.startswith(('knowledge-', 'belief-study-', 'arena-opening-')):
            continue
        config = json.loads(config_path.read_text())
        if (config.get('candidate'), config.get('opponent')) != ('research', 'research'):
            continue
        if config.get('implementation') != 'cpp' or config.get('opponent_implementation') != 'cpp':
            continue
        summary_path = directory / 'summary.json'
        if not summary_path.exists():
            continue
        summary = json.loads(summary_path.read_text())
        for record in summary['games']:
            replay_path = directory / record['replay']
            replay = json.loads(replay_path.read_text())
            if record.get('failure') or replay['reason'] not in ('King capturable', 'Threefold repetition', 'Fifty-move rule', 'Stalemate'):
                excluded['failureOrUnsupportedEnding'] += 1
                continue
            if replay['result'] not in ('1-0', '0-1', '1/2-1/2'):
                excluded['unfinished'] += 1
                continue
            trajectory = sha(json.dumps([f.get('move') for f in replay['frames']], separators=(',', ':')).encode())
            if trajectory in seen:
                if seen[trajectory] != replay['result']:
                    raise ValueError('Identical trajectories with conflicting outcomes')
                excluded['duplicateTrajectory'] += 1
                continue
            seen[trajectory] = replay['result']
            # Shared seed keeps colors, controls, and ablations together globally.
            group = 'seed:' + str(record['seed'])
            games.append({'id': trajectory, 'group': group, 'split': split_group(group),
                          'path': str(replay_path.relative_to(ROOT)),
                          'sha256': digest_file(replay_path), 'configPath': str(config_path.relative_to(ROOT)),
                          'configSha256': digest_file(config_path), 'seed': record['seed'],
                          'color': record['color'], 'result': replay['result'], 'reason': replay['reason'],
                          'family': directory.name.split('-')[0], 'plies': len(replay['frames']) - 1,
                          'candidateArgs': config.get('candidate_arg', []),
                          'opponentArgs': config.get('opponent_arg', []),
                          'seconds': config['seconds'], 'baseTime': config['base_time'],
                          'increment': config['increment'], 'worlds': config['worlds'],
                          'candidateBinary': config.get('cppSha256'),
                          'opponentBinary': config.get('opponentCppSha256')})
    if not games:
        raise ValueError('No eligible local games')
    manifest = {'version': 'fog-value-dataset-v1', 'createdAt': datetime.now(timezone.utc).isoformat(),
                'splitSalt': 'fog-value-v1', 'stride': stride, 'firstPly': 8, 'features': FEATURES,
                'label': 'Final white score (win=1, draw=0.5, loss=0) under historical continuation policies',
                'selection': 'Completed C++ research-v-research games from knowledge, belief-study, arena-opening prefixes',
                'excluded': dict(excluded), 'games': games}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'manifest': str(output), 'sha256': digest_file(output),
                      'games': len(games), 'splits': dict(Counter(g['split'] for g in games)),
                      'groups': len(set(g['group'] for g in games)), 'excluded': dict(excluded)}, indent=2))


def prepare_arena(source, output, stride):
    if output.exists():
        raise ValueError('Refusing to overwrite a frozen arena holdout')
    games, seen = [], set()
    for path in sorted((source / 'replays').glob('*.json')):
        replay = json.loads(path.read_text())
        if replay['result'] not in ('1-0', '0-1', '1/2-1/2'):
            continue
        if replay['reason'] not in ('King capturable', 'Threefold repetition', 'Fifty-move rule', 'Stalemate'):
            continue
        trajectory = sha(json.dumps([f.get('move') for f in replay['frames']], separators=(',', ':')).encode())
        if trajectory in seen:
            continue
        seen.add(trajectory)
        games.append({'id': trajectory, 'group': 'arena:' + replay['id'], 'split': 'test',
                      'path': str(path.resolve().relative_to(ROOT)), 'sha256': digest_file(path),
                      'result': replay['result'], 'reason': replay['reason'], 'family': 'arena',
                      'plies': len(replay['frames']) - 1, 'opponents': [replay['white'], replay['black']],
                      'whiteVersion': replay.get('whiteVersion'), 'blackVersion': replay.get('blackVersion'),
                      'url': 'https://www.mit.edu/~6.7980/fow/?tab=arena&game=' + replay['id']})
    manifest = {'version': 'fog-value-arena-holdout-v1', 'createdAt': datetime.now(timezone.utc).isoformat(),
                'stride': stride, 'firstPly': 8, 'features': FEATURES, 'games': games,
                'selectionSha256': digest_file(source / 'selection.json'),
                'selection': 'Entire prior 110-game public scout sample; no model fitting or tuning on arena outcomes.',
                'limitations': 'Recent top-team sample is not random or opponent balanced; repeated teams create dependence.'}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'manifest': str(output), 'sha256': digest_file(output), 'games': len(games)}))


def extract(manifest_path, output, probe, engine, split):
    if output.exists():
        raise ValueError('Refusing to overwrite extracted features')
    if not probe.is_file() or not engine.is_file():
        raise ValueError('Native probe and Stockfish executable must exist')
    manifest = json.loads(manifest_path.read_text())
    rows, commands = [], []
    for game in manifest['games']:
        if split != 'all' and game['split'] != split:
            continue
        path = ROOT / game['path']
        if digest_file(path) != game['sha256']:
            raise ValueError('Replay changed after split lock: ' + str(path))
        replay = json.loads(path.read_text())
        board = FowBoard()
        for after in replay['frames'][1:]:
            parent = board.fen(en_passant='fen', promoted=True)
            board.push(chess.Move.from_uci(after['move']))
            actual = ''.join(board.piece_at(sq).symbol() if board.piece_at(sq) else '-' for sq in range(64))
            if actual != after['board']:
                raise ValueError('Replay reconstruction mismatch')
            ply = after['ply']
            if ply < manifest['firstPly'] or (ply - manifest['firstPly']) % manifest['stride']:
                continue
            # In particular, threefold repetition needs the complete history;
            # the native state-only terminal probe cannot detect that ending.
            if ply == game['plies']:
                continue
            commands.append(parent + '\t' + after['move'])
            rows.append({'game': game['id'], 'group': game['group'], 'split': game['split'],
                         'family': game['family'], 'ply': ply, 'remainingPlies': game['plies'] - ply,
                         'opponents': game.get('opponents', []),
                         'searchSecondsBudget': game.get('seconds'),
                         'baseTime': game.get('baseTime'), 'increment': game.get('increment'),
                         'label': {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[game['result']]})
    response = subprocess.run([str(probe.resolve()), str(engine.resolve())],
                              input='\n'.join(commands) + '\n', text=True, capture_output=True,
                              check=True, timeout=600)
    values = [json.loads(s) for s in response.stdout.splitlines()]
    if len(values) != len(rows):
        raise ValueError('Native feature count mismatch')
    result = []
    terminal_count = 0
    for row, value in zip(rows, values):
        if value['terminal']:
            terminal_count += 1
            continue
        if len(value['features']) != len(FEATURES):
            raise ValueError('Feature count mismatch')
        result.append({**row, **value})
    data = {'manifestSha256': digest_file(manifest_path), 'probeSha256': digest_file(probe),
            'engineSha256': digest_file(engine), 'split': split, 'features': FEATURES,
            'sourceSha256': {name: digest_file(ROOT / name) for name in
                             ['benchmarks/fog_value_dataset.py', 'benchmarks/fog_value_probe.cpp',
                              'native/fog_evaluator.hpp', 'native/runtime.hpp', 'native/belief.cpp']},
            'terminalRowsExcluded': terminal_count, 'rows': result}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, separators=(',', ':')) + '\n')
    print(json.dumps({'output': str(output), 'rows': len(result),
                      'games': len(set(r['game'] for r in result)), 'terminalRowsExcluded': terminal_count}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    p = sub.add_parser('prepare')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--stride', type=int, default=5)
    a = sub.add_parser('prepare-arena')
    a.add_argument('--source', type=Path, required=True)
    a.add_argument('--output', type=Path, required=True)
    a.add_argument('--stride', type=int, default=5)
    e = sub.add_parser('extract')
    e.add_argument('--manifest', type=Path, required=True)
    e.add_argument('--output', type=Path, required=True)
    e.add_argument('--probe', type=Path, required=True)
    e.add_argument('--engine', type=Path, required=True)
    e.add_argument('--split', choices=['train', 'validation', 'test', 'all'], required=True)
    args = parser.parse_args()
    if args.mode in ('prepare', 'prepare-arena'):
        if args.stride < 1 or args.stride % 2 == 0:
            parser.error('Use a positive odd stride to alternate side-to-move within each game')
        if args.mode == 'prepare':
            prepare(args.output, args.stride)
        else:
            prepare_arena(args.source, args.output, args.stride)
    else:
        extract(args.manifest, args.output, args.probe, args.engine, args.split)


if __name__ == '__main__':
    main()
