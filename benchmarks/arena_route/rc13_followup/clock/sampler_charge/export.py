"""Bound the search seconds that correcting duplicate sampler accounting could return."""
import hashlib
import json
from pathlib import Path
from statistics import median

root = Path('/mnt/md0/jcliu/fow-arena-route/runs')
out = {}
for op, expected in [('v10', 200), ('v9', 100), ('v8',100)]:
    base = root / ('attack-confirm-'+op)
    starts = sorted((base/'metrics').glob('A3-*.candidate.jsonl'))
    if len(starts) != expected:
        raise ValueError(('incomplete archive', op, len(starts)))
    games = []
    for path in starts:
        with path.open() as src:
            rows = [json.loads(l) for l in src]
        timed = [r for r in rows if r.get('samplerSeconds') is not None and r.get('constructionSeconds') is not None]
        durations = [r['samplerSeconds'] for r in timed]
        if any(s < 0 or s > r['constructionSeconds']+.00001 for s,r in zip(durations,timed)):
            raise ValueError(('sampler outside construction',path.name))
        games.append(dict(slot=path.name.split('.')[0],turns=len(rows),timed=len(timed),nonzero=sum(x>0 for x in durations),
                          aboveTenMilliseconds=sum(x>.010 for x in durations),totalSeconds=sum(durations),
                          maxSeconds=max(durations,default=0),source=hashlib.sha256(path.read_bytes()).hexdigest()))
    sums = [g['totalSeconds'] for g in games]
    out[op] = dict(games=games,summary=dict(games=len(games),turns=sum(g['turns'] for g in games),
        timed=sum(g['timed'] for g in games),nonzero=sum(g['nonzero'] for g in games),
        aboveTenMilliseconds=sum(g['aboveTenMilliseconds'] for g in games),seconds=sum(sums),
        medianSecondsPerGame=median(sums),maxSecondsPerTurn=max(g['maxSeconds'] for g in games)))
print(json.dumps(out))
