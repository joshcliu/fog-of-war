"""Test availability of material threats in reconstructed private RC13 world samples."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from exchange import chess, referee, forecast_grade


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open('x') as out:
        json.dump(value, out, indent=2)
        out.write('\n')


def archives(paths):
    games = {}
    for path in paths:
        with tarfile.open(path) as tar:
            for member in tar:
                name = Path(member.name)
                if not member.isfile() or not name.name.startswith('A3-') or not name.name.endswith('.json.gz'):
                    continue
                op = name.parts[0].split('-')[-1] if len(name.parts) > 1 else 'v10'
                key = (op, name.name.split('.')[0])
                if key in games:
                    raise ValueError(key)
                games[key] = json.loads(gzip.decompress(tar.extractfile(member).read()))['frames']
    return games


def true_move(frames, ply):
    board = referee.FowBoard()
    counts = Counter([referee.position_key(board)])
    for f in frames[1:ply+1]:
        board.push_uci(f['move'])
        counts[referee.position_key(board)] += 1
    move = chess.Move.from_uci(frames[ply+1]['move'])
    return forecast_grade(board, counts, move)


def select(records, games):
    pairs = []
    missing = []
    for op in ('v10', 'v9', 'v8'):
        panel = records[op]
        eligible = []
        for slot, row in sorted(panel.items()):
            event = row.get('firstConcession')
            if (event and row['outcome'] != 'win' and event['capturer'] == '?' and
                    not event['originalGrade']['clears'] and event['certifiedAlternatives']):
                eligible.append(slot)
        cases = eligible[:4]
        if len(cases) < 4:
            raise ValueError(('too few cases', op))
        used = set(cases)
        for slot in cases:
            color = slot.split('-')[-1]
            turn = panel[slot]['firstConcession']['turn']
            ply = 2*(turn-1) + (color == 'black')
            for control, row in sorted(panel.items()):
                if (control in used or not control.endswith(color) or
                        row.get('outcome') != panel[slot]['outcome']):
                    continue
                frames = games[op, control]
                if len(frames) > ply + 1 and true_move(frames, ply)['clears']:
                    used.add(control)
                    pairs.append(dict(op=op, case=slot, control=control, ply=ply, turn=turn, color=color))
                    break
            else:
                missing.append(dict(op=op, case=slot, turn=turn, error='no eligible exact matched control'))
    return pairs, missing


def sample(folder, frames, p):
    ply, color = p['ply'], p['color']
    white = color == 'white'
    lines = []
    for i, frame in enumerate(frames[:ply+1]):
        lines.append('O ' + frame[color])
        if i < ply and (i % 2 == 0) == white:
            lines.append('A ' + frames[i+1]['move'])
    stream = ('\n'.join(lines)+'\n').encode()
    raw = subprocess.run([folder/'sample', folder/'model/policy.bin', folder/'model/book.bin', color],
                         input=stream, capture_output=True, timeout=300)
    if raw.returncode:
        raise ValueError((raw.returncode, raw.stderr.decode()[-500:]))
    rows = raw.stdout.decode().splitlines()
    n, weights, repairs = map(int, rows[0].split())
    hist = [Counter(), Counter()]
    grades = {}
    move = chess.Move.from_uci(frames[ply+1]['move'])
    for line in rows[1:]:
        arm, fen = line.split(' ', 1)
        hist[int(arm)][fen] += 1
        if fen in grades:
            continue
        board = referee.FowBoard(fen)
        if (board.turn != white or referee.observation(board, white) != frames[ply][color] or
                move not in referee.fow_moves(board)):
            raise ValueError(('inconsistent private hypothesis', color, str(move), fen))
        grades[fen] = forecast_grade(board, Counter([referee.position_key(board)]), move)
    if any(sum(h.values()) != 32 for h in hist):
        raise ValueError('wrong sample count')
    danger = [sum(k for f,k in h.items() if not grades[f]['clears']) / 32 for h in hist]
    return dict(positions=n, weights=weights, repairs=repairs, streamSha256=hashlib.sha256(stream).hexdigest(),
                move=move.uci(), uniform=danger[0], weighted=danger[1], samples=hist, grades=grades)


def main(census, a1, a2, folder, dest, package):
    dest.mkdir(exist_ok=True)
    if any(dest.iterdir()):
        raise FileExistsError('refusing to overwrite pilot outputs')
    if digest(package) != '2752116c4b4a05bdd596a901d40079320cb4a211aa52091cdb989429a6b3e9de':
        raise ValueError('unexpected release')
    games = archives([a1, a2])
    with gzip.open(census) as source:
        pairs, missing = select(json.load(source)['games'], games)
    files = [census, a1, a2, package, Path(__file__), Path(__file__).with_name('hidden-world-pilot.json'),
             Path(__file__).with_name('exchange.py'), Path(__file__).with_name('private_worlds.cpp'),
             folder/'sample', folder/'native/belief.cpp', folder/'model/policy.bin', folder/'model/book.bin']
    save(dest/'selection.json', dict(pairs=pairs, missing=missing, sha256={f.name:digest(f) for f in files}))
    scores = {}
    errors = list(missing)
    for p in pairs:
        for role in ('case', 'control'):
            slot, op = p[role], p['op']
            key = f'{op}-{slot}'
            try:
                row = sample(folder, games[op,slot], p)
                save(dest/(key+'.json'), row)
                scores[key] = row
            except (ValueError, subprocess.TimeoutExpired) as exc:
                errors.append(dict(slot=key, error=str(exc)))
                save(dest/(key+'-error.json'), errors[-1])
                if isinstance(exc, ValueError) and 'inconsistent private hypothesis' in str(exc):
                    raise
    stats = {}
    for arm in ('weighted','uniform'):
        stats[arm] = {}
        for op in ('v10','v9','v8'):
            diffs = []
            for p in pairs:
                if p['op'] != op:
                    continue
                case, control = [scores.get(f'{op}-{p[role]}') for role in ('case','control')]
                if case and control:
                    diffs.append(case[arm]-control[arm])
            stats[arm][op] = dict(differences=diffs, higher=sum(d>0 for d in diffs), lower=sum(d<0 for d in diffs))
    passed = (not errors and sum(s['higher'] for s in stats['weighted'].values()) >= 9 and
              all(s['higher'] > s['lower'] for s in stats['weighted'].values()))
    decision = dict(scores=stats, errors=errors, passPrivateWorkerDiagnostic=passed)
    save(dest/'decision.json', decision)
    print(json.dumps(decision))


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
