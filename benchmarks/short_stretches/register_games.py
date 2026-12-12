from pathlib import Path
import hashlib,json,random
from datetime import datetime,timezone
R=Path(__file__).resolve().parents[2]; ID='sketch5-short-stretch-games-2026-11-17-v1'; FIT='results/sketch5-short-stretch-proposal-2026-11-17-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
fit=json.loads((R/FIT/'gate.json').read_text());assert fit['passed'] and sha(R/FIT/'model.json')==fit['model']
files=[str(x.relative_to(R)) for x in (R/'benchmarks/short_stretches').iterdir() if x.suffix in ('.py','.md')]
files+=['benchmarks/misty_bridge/adapter.py','benchmarks/misty_fog_rules/repair.py','benchmarks/continual_search/resources.py','benchmarks/misty_issue_combination/parallel_remainder.py','benchmarks/compute_slot.py','vendor/mit-starter/referee.py','benchmarks/belief_value/data.py','scripts/learning/process_tree.py','scripts/remote_worker.py']
stream='results/sketch5-private-teacher-2026-11-14-v2/game-0000/white-private.json'
manifest='results/sketch5-misty-system-allocator-2026-11-02-v1/installation-manifest.json'
games=[]
for st,n,first in [('safety',1,591711801),('screen',12,591711901)]:
    for a,b in [('bridge','plain'),('bridge','rerank'),('rerank','plain')]:
        for seed in range(first,first+n):
            for color in ('white','black'):
                games.append(dict(id=f'{st}-{a}-{b}-{seed}-{color}',stage=st,a=a,b=b,seed=seed,color=color))
for file in (R/'benchmarks/plans').glob('*.json'):
    if '5917119' in file.read_text() or '5917118' in file.read_text():
        raise ValueError('possible seed overlap: '+str(file))
random.Random(590171153).shuffle(games)
plan=dict(id=ID,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),resourceProfile='learning-rss-v1',gpus=[],wallSeconds=14400,
          runner='benchmarks/short_stretches/games.py',python='.venv-attacker-v1/bin/python',enginePython='.build/misty-system-allocator-v1/venv/bin/python',
          output='results/'+ID,model=FIT+'/model.json',fitGate=FIT+'/gate.json',manifest=manifest,qualificationStream=stream,games=games,
          resources=dict(maximumWorkers=20,reserveGiB=40,rssGateGiB=8,placementSampleSeconds=2),
          rules='Pinned in benchmarks/short_stretches/design.md; 32 roots, 2/4/6-ply reconstructed witnesses, 96 native candidate roots, <=16 extra when native candidates exist, up to 40 complete private witnesses; normal 180+2. Log all failures; a failed safety cohort prevents normal clocks.',
          dataGate='Complete private certificates and a demonstrable rewind around forced depletion. Native empty/selected new roots are separate. Both controls share protocol and genuine-native-depletion emergency handling. No source/default deployment.',
          selection='Complete 3 balanced 24-game cells, zero failures and 15/24 against both plain and rerank and at least 4 actual bridge games with new chosen search roots. Confirmation only.',
          hashes={n:sha(R/n) for n in files},remoteHashes={n:sha(R/n) for n in (FIT+'/model.json',FIT+'/gate.json',stream,manifest)})
with (R/'benchmarks/plans'/(ID+'.json')).open('x') as f:json.dump(plan,f,indent=2)
