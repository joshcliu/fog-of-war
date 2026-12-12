"""Read-only export of override telemetry from the frozen arena-route ledgers."""
from pathlib import Path
import gzip
import json
import sys

root=Path('/mnt/md0/jcliu/fow-arena-route/runs')
groups=[(f'attack-confirm-{o}','A3') for o in ('v10','v9','v8')]
groups +=[(f'v11rc{v}-confirm-{o}','v11') for v in (2,7) for o in ('v10','v9','v8')]
keys='seq move kingSearchedMove positions kingScanned kingRiskWhole kingRiskBestWhole kingRereadSearched kingRereadBest beliefTrims'.split()
with gzip.GzipFile(fileobj=sys.stdout.buffer,mode='wb') as out:
    for group,arm in groups:
        for f in sorted((root/group/'metrics').glob(arm+'-*.candidate.jsonl')):
            rows=[json.loads(line) for line in f.read_text().splitlines()]
            key=group+'/'+f.name.split('.')[0]
            seen=set();found=[]
            for i,r in enumerate(rows):
                if not r.get('kingOverride'):continue
                seq=int(r['seq'])
                if seq in seen:raise ValueError((key,seq))
                seen.add(seq)
                found.append({k:r.get(k) for k in keys})
            out.write((json.dumps([key,len(rows),found])+'\n').encode())
