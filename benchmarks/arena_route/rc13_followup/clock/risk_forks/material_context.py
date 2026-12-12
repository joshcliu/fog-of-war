"""Reconstruct private material at each first risky decision, then grade outcomes."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean
import sys
import tarfile

VALUES = dict(p=1, n=3, b=3, r=5, q=9, k=0)
RISK_RUN = 'rc13-clock-risk-live-forks-20261130-v1'


def band(value):
    return 'behind' if value <= -3 else 'ahead' if value >= 3 else 'level'


def material(view, white):
    return sum(VALUES[c.lower()] for c in view if c.isalpha() and c.isupper() == white)


def capture(view, move, white):
    def square(s):
        return ord(s[0]) - ord('a') + 8 * (int(s[1]) - 1)
    mover, target = view[square(move[:2])], view[square(move[2:4])]
    if not mover.isalpha() or mover.isupper() != white or target == '?':
        raise ValueError(('invalid private move', move, view))
    if target.isalpha():
        if target.isupper() == white:
            raise ValueError(('captured own piece', move))
        return VALUES[target.lower()]
    return int(mover.lower() == 'p' and move[0] != move[2])


def balances(frames, color):
    # Index is the mover's own turn, starting at one. The true balance is audit-only.
    white = color == 'white'
    captured = 0
    result = [None]
    for ply in range(int(not white), len(frames), 2):
        f = frames[ply]
        view = f[color]
        if f['ply'] != ply or len(view) != 64:
            raise ValueError('invalid frame')
        estimate = material(view, white) - (39 - captured)
        true = material(f['board'], white) - material(f['board'], not white)
        if any(x != '?' and x != y for x, y in zip(view, f['board'])):
            raise ValueError('invalid private projection')
        result.append((estimate, true))
        if ply + 1 < len(frames):
            captured += capture(view, frames[ply + 1]['move'], white)
    return result


def score(result, color):
    if result == '1/2-1/2':
        return .5
    if result not in ('1-0', '0-1'):
        raise ValueError(result)
    return int((result == '1-0') == (color == 'white'))


def grade_archives(archives, traces, risks):
    games = {}
    for path in archives:
        with tarfile.open(path) as tar:
            for obj in tar:
                f = Path(obj.name)
                if not obj.isfile() or not f.name.startswith('A3-') or not f.name.endswith('.json.gz'):
                    continue
                op = f.parts[0].split('-')[-1] if len(f.parts) > 1 else 'v10'
                slot = f.name.split('.')[0]
                key = (op, slot)
                if key in games:
                    raise ValueError(('duplicate archived game', key))
                trace, risk = traces[key], risks[key]
                data = tar.extractfile(obj).read()
                if hashlib.sha256(data).hexdigest() != trace['replaySHA256']:
                    raise ValueError(('replay changed', key))
                if trace.get('excluded'):
                    continue
                g = json.loads(gzip.decompress(data))
                _, pair, color = slot.split('-')
                if g[color] != 'A3' or risk['result'] != g['result']:
                    raise ValueError(('wrong game', key))
                first = risk['triggered'][0] if risk['triggered'] else None
                if first:
                    ply = int(color == 'black') + 2 * (first[0] - 1)
                    if g['frames'][ply + 1]['move'] != first[1]:
                        raise ValueError(('wrong trigger', key))
                games[key] = dict(color=color, pair=pair, first=first, score=score(g['result'], color),
                                  played=(len(g['frames']) - int(color == 'black')) // 2,
                                  balances=balances(g['frames'], color))
    if set(games) != {k for k, v in traces.items() if not v.get('excluded')}:
        raise ValueError('unmatched games')
    panels = {}
    for op in ('v10','v9','v8'):
        sample = [v for (o, _), v in games.items() if o == op]
        bins = defaultdict(Counter)
        earlier = Counter()
        matched = []
        changed = 0
        for g in sample:
            if not g['first']:
                continue
            turn = g['first'][0]
            private, true = g['balances'][turn]
            group = band(private)
            changed += group != band(true)
            earlier[band(g['balances'][turn-5][0])] += 1
            b = bins[group]
            b['games'] += 1
            b['diedImmediately'] += g['first'][-1]
            b[{1:'wins', .5:'draws', 0:'losses'}[g['score']]] += 1
            pool = [h for h in sample if h['pair'] != g['pair'] and h['color'] == g['color']
                    and h['played'] >= turn and (not h['first'] or h['first'][0] > turn)]
            if pool:
                matched.append((private <= -3, mean(h['balances'][turn][0] <= -3 for h in pool),
                                g['score'], mean(h['score'] for h in pool), len(pool)))
        panels[op] = dict(games=len(sample), firstByPrivateBand=bins, fiveTurnsEarlier=earlier,
                          truthBandDifferent=changed, matchedFocals=len(matched),
                          matchedMean=dict(zip(('behindFirst','behindControls','pointsFirst','pointsControls','controlsPerGame'),
                                               map(mean, zip(*matched)))))
    return panels


def grade_forks(prefixes, receipt):
    rows = [r for r in receipt['studies'][RISK_RUN]['forkRows'] if r['forked']]
    counts = defaultdict(Counter)
    with tarfile.open(prefixes) as tar:
        if len(tar.getmembers()) != len(rows):
            raise ValueError('incomplete prefix archive')
        for r in rows:
            color = r['color']
            path = f"starts/{r['pair']:03d}-{color}/prefix.json.gz"
            g = json.loads(gzip.decompress(tar.extractfile(path).read()))
            f = g['frames'][-1]
            if f['ply'] != r['ply'] or f['ply'] % 2 != int(color == 'black'):
                raise ValueError(('wrong fork seat', path))
            private, true = balances(g['frames'], color)[-1]
            b = counts[band(private)]
            b['forks'] += 1
            b['truthBandDifferent'] += band(private) != band(true)
            a = score(r['endings']['alternative']['result'], color)
            s = score(r['endings']['stock']['result'], color)
            b['netPoints'] += a - s
            b['netWins'] += int(a == 1) - int(s == 1)
            b['better' if a > s else 'worse' if a < s else 'tied'] += 1
    return dict(utc=receipt['utc'], completedStarts=len(receipt['studies'][RISK_RUN]['forkRows']),
                served=len(rows), privateBands=counts)


if __name__ == '__main__':
    archive1, archive2, trace_file, risk_file, prefixes, receipt_file, dest = map(Path, sys.argv[1:])
    with gzip.open(trace_file,'rt') as f:
        traces = {(r['opponent'],r['slot']):r for r in map(json.loads,f)}
    with gzip.open(risk_file,'rt') as f:
        risks = {(r['study'].split('-')[-1],r['slot']):r for r in map(json.loads,f) if r['study'].startswith('attack-confirm-')}
    report = dict(archives=grade_archives([archive1,archive2],traces,risks),
                  prospective=grade_forks(prefixes,json.loads(receipt_file.read_bytes())))
    inputs = [archive1,archive2,trace_file,risk_file,prefixes,receipt_file,Path(__file__),
              Path(__file__).with_name('material-context-protocol.json')]
    report['sha256'] = {f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs}
    with dest.open('x') as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write('\n')
    print(json.dumps({'v10':report['archives']['v10'],'forks':report['prospective']}))
