"""Export played-action features. Only geometry() receives input for prediction."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

RUNS = Path('/mnt/md0/jcliu/fow-arena-route/runs')
DIRECTIONS = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]


def square(uci):
    return ord(uci[0]) - ord('a') + 8 * (int(uci[1]) - 1)


def geometry(view, memory, ply, move, white):
    """Compute the proposed move's own-piece occupancy without revealing any new square."""
    src, dst = square(move[:2]), square(move[2:4])
    king = 'K' if white else 'k'
    moving = view[src]
    if moving not in ('PNBRQK' if white else 'pnbrqk'):
        raise ValueError(('missing own piece', move))
    pos = list(view)
    pos[src], pos[dst] = '-', moving
    if moving == king and abs(dst - src) == 2:
        rook_src, rook_dst = (src + 3, src + 1) if dst > src else (src - 4, src - 1)
        pos[rook_src], pos[rook_dst] = '-', 'R' if white else 'r'
    if moving.lower() == 'p' and src % 8 != dst % 8 and view[dst] == '-':
        pos[dst + (-8 if white else 8)] = '-'
    k = pos.index(king)
    for dx, dy in DIRECTIONS:
        x, y = k % 8 + dx, k // 8 + dy
        attackers = 'qb' if dx and dy else 'qr'
        if not white:
            attackers = attackers.upper()
        while 0 <= x < 8 and 0 <= y < 8:
            i = y * 8 + x
            if pos[i] not in '-?':
                break
            piece, seen = memory[i]
            if pos[i] == '?' and piece in attackers and ply - seen <= 16:
                return int(moving == king), 1
            x += dx
            y += dy
    return int(moving == king), 0


def audit(root, slot, seeds):
    arm, pair, seat = slot.split('-')
    side = int(seat == 'black')
    replay = (root / 'games' / (slot + '.json.gz')).read_bytes()
    trace = (root / 'metrics' / (slot + '.candidate.jsonl')).read_bytes()
    result = dict(study=root.name, pair=int(pair), seat=seat, seeds=seeds,
                  replayHash=hashlib.sha256(replay).hexdigest(), traceHash=hashlib.sha256(trace).hexdigest())
    g = json.loads(gzip.decompress(replay))
    rows = [json.loads(line) for line in trace.splitlines()]
    frames = g['frames']
    if g[seat] != arm or g['timeControl'] != {'baseSeconds':180,'incrementSeconds':2}:
        raise ValueError(('unexpected release or clock', slot))
    views = {}
    for e in g['protocol']['events']:
        if e['side'] == seat and e['direction'] == 'input' and len(e['text']) == 64:
            if e['ply'] in views and views[e['ply']] != e['text']:
                raise ValueError(('conflicting private view', slot, e['ply']))
            views[e['ply']] = e['text']
    if len(range(side, len(frames)-1, 2)) != len(rows):
        return dict(**result, exclude='action count')
    memory = [('?', -100)] * 64
    out = []
    for ply, frame in enumerate(frames[:-1]):
        if views.get(ply) != frame[seat]:
            return dict(**result, exclude='private transcript')
        view = views[ply]
        for i, piece in enumerate(view):
            if piece != '?':
                memory[i] = piece, ply
        if ply % 2 != side:
            continue
        r = rows[ply // 2]
        move = frames[ply+1]['move']
        if r['decision'] != ply // 2 + 1 or r['move'] != move or abs(r['bank']-frame['clocks'][side]) > .0001:
            return dict(**result, exclude='clock or action mismatch')
        if r['decision'] < 12 or r.get('decisionSource') != 'search':
            continue
        if not r.get('positions') or r.get('kingScanned') != r['positions']:
            continue
        if any(r.get(key) for key in ('deepOverride','unpredictSwitch','layerOverride')):
            continue
        prob = r['kingRiskBestWhole' if r.get('kingOverride') else 'kingRiskWhole']
        least = r['kingRiskLeast']
        if not (0 <= least <= prob + .000001 and 0 <= prob <= 1.000001):
            raise ValueError(('invalid risk', slot, ply, least, prob))
        king, ray = geometry(view, memory, ply, move, not side)
        died = (ply == len(frames)-2 and g['reason'] == 'King capturable' and
                g['result'] == ('1-0' if side else '0-1'))
        out.append([ply, move, prob, king, ray, int(died), int(prob-least >= .05)])
    return dict(**result, gameResult=g['result'], turns=out)


def main():
    with gzip.GzipFile(fileobj=sys.stdout.buffer, mode='wb', mtime=0) as dst:
        for name, arm in [('attack-confirm','A3'), ('rc12','rc12')]:
            for opponent, expected in [('v10',200), ('v9',100), ('v8',100)]:
                directory = RUNS / (name + '-' + opponent)
                ledger = defaultdict(set)
                for line in (directory/'rows.jsonl').read_text().splitlines():
                    r = json.loads(line)
                    if r['arm'] == arm and not r['infra']:
                        ledger[r['pair'],r['color']].add((r['candidateSeed'], r['opponentSeed']))
                files = sorted((directory/'games').glob(arm+'-*.json.gz'))
                if len(files) != expected:
                    raise ValueError(('incomplete cohort', directory, len(files)))
                for file in files:
                    slot = file.name.split('.')[0]
                    _, pair, seat = slot.split('-')
                    seed = ledger[int(pair),seat]
                    if len(seed) != 1:
                        raise ValueError(('seed provenance', slot))
                    rec = audit(directory, slot, next(iter(seed)))
                    dst.write((json.dumps(rec,separators=(',',':'))+'\n').encode())


if __name__ == '__main__':
    main()
