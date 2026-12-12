from pathlib import Path
import json,hashlib
from datetime import datetime,timezone
R=Path(__file__).resolve().parents[2]; name='sketch5-short-stretch-proposal-2026-11-17-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
base=R/'results/sketch5-private-teacher-2026-11-14-v2'
archive=json.loads((base/'collection.json').read_text());assert archive['dataGate']
games=[]; seen=set(); limit={}
# Retain the original family partitions and additionally disallow a shared ten-ply opening across partitions.
for split in ('train','validation','test'):
    new=set()
    for row in archive['results']:
        g=row['spec']; idx=g['index']
        if g['split']!=split:continue
        f=base/f'game-{idx:04d}/referee.json'; r=json.loads(f.read_bytes())
        key=tuple(r['moves'][:10])
        if len(key)<10 or key in seen:continue
        assert row['audit']['passed'] and not row['censored']
        new.add(key);games.append(dict(index=idx,family=g['family'],split=split,path=str(f.relative_to(R)),opponent=g['opponent']))
    seen.update(new)
p=dict(id=name,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),runner='benchmarks/short_stretches/fit.py',
       resourceProfile='learning-rss-v1',python='.venv-attacker-v1/bin/python',gpus=list(range(4)),wallSeconds=7200,output='results/'+name,
       trainSeed=590171151,games=games,hypothesis='Later private sightings through the current query help reconstruct two- to six-ply suffixes; each hidden move is drawn on a hypothetical legal prefix.',
       gate='On both frozen validation and test: >=16 games and >=100 ambiguous out-of-sight actions; mean per-game NLL at least .02 nats better than uniform and better than the same sealed model with subsequent evidence withheld. Any integrity failure stops the stage. No tuning on these data.',
       next='Independent private transcript replay and exact legality/terminal checks before color-paired games. Root cap 32, 180+2. Fresh matched bridge vs plain and bridge vs rerank plus paired rerank vs plain. No release changes.',
       hashes={},remoteHashes={str((base/'collection.json').relative_to(R)):sha(base/'collection.json'),**{g['path']:sha(R/g['path']) for g in games}})
for s in ('benchmarks/short_stretches/proposal.py','benchmarks/short_stretches/fit.py','benchmarks/short_stretches/register_fit.py','benchmarks/short_stretches/worker.py','benchmarks/short_stretches/dispatch.py','benchmarks/compute_slot.py','scripts/learning/process_tree.py','scripts/remote_worker.py','benchmarks/belief_value/data.py','vendor/mit-starter/referee.py'):
    p['hashes'][s]=sha(R/s)
path=R/'benchmarks/plans'/(name+'.json')
with path.open('x') as f:json.dump(p,f,indent=2)
print({k:sum(g['split']==k for g in games) for k in ('train','validation','test')})
