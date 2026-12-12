"""Export matched, private RC13 search readings from the three frozen field archives."""
import gzip
import hashlib
import json
from pathlib import Path
import sys


def one_game(directory, path):
    replay_bytes = path.read_bytes()
    trace = (directory / 'metrics' / (path.name.split('.')[0] + '.candidate.jsonl')).read_bytes()
    game = json.loads(gzip.decompress(replay_bytes))
    slot = path.name.split('.')[0]
    color = slot.split('-')[-1]
    side = int(color == 'black')
    if game[color] != 'A3':
        raise ValueError(('unexpected candidate', slot))
    frames = game['frames']
    turns = list(range(side, len(frames) - 1, 2))
    metrics = [json.loads(line) for line in trace.splitlines()]
    record = dict(slot=slot, opponent=directory.name.split('-')[-1], outcome=game['result'],
                  replaySHA256=hashlib.sha256(replay_bytes).hexdigest(),
                  traceSHA256=hashlib.sha256(trace).hexdigest())
    if len(metrics) != len(turns):
        return dict(record, excluded='turn count')
    samples = []
    for index, (ply, m) in enumerate(zip(turns, metrics), 1):
        if (m['decision'] != index or m['move'] != frames[ply + 1]['move']
                or abs(m['bank'] - frames[ply]['clocks'][side]) > 0.0001):
            return dict(record, excluded='move or bank at own turn ' + str(index))
        if (m.get('decisionSource') != 'search' or not m.get('positions')
                or m.get('kingScanned') != m['positions'] or m.get('kingRiskSample') is None
                or m.get('kingValueSearched') is None):
            continue
        override = m['kingOverride']
        searched = m['kingSearchedMove'] if override else m['move']
        samples.append([index, searched, m['kingValueSearched'], m['kingRiskSample'], override])
    return dict(record, samples=samples)


if __name__ == '__main__':
    root = Path('/mnt/md0/jcliu/fow-arena-route/runs')
    with gzip.GzipFile(fileobj=sys.stdout.buffer, mode='wb', mtime=0) as stream:
        for opponent, expected in [('v10', 200), ('v9', 100), ('v8', 100)]:
            directory = root / ('attack-confirm-' + opponent)
            paths = sorted((directory / 'games').glob('A3-*.json.gz'))
            if len(paths) != expected:
                raise ValueError(('missing replays', opponent, len(paths)))
            for path in paths:
                record = one_game(directory, path)
                stream.write((json.dumps(record, separators=(',', ':')) + '\n').encode())
