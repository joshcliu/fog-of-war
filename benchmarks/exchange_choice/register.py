"""Pin the frozen payloads, sealed private choices and all four branches per repeat."""
from datetime import datetime, timezone
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def main():
    base=ROOT/'benchmarks/exchange_choice';design=read(base/'design.json')
    old=read(ROOT/'benchmarks/plans/sketch5-private-material-exchange-2026-11-16-v1.json')
    trace=(ROOT/design['origins']).parent
    cases=read(trace/'selected.json')
    assert len(cases)==32 and read(trace/'supply.json')['passed']
    release=ROOT/'results/sketch5-fast-material-games-2026-11-18-v1'
    opponents={'release':'release','rc4':'memory'}
    packages={};remote=read(trace/'sources.json')
    for name,arm in opponents.items():
        dest=release/arm/'package'
        mf=dest/'package-manifest.json'
        remote[str(mf.relative_to(ROOT))]=sha(mf)
        for k,v in read(mf)['files'].items():
            remote[str((dest/k).relative_to(ROOT))]=v['sha256']
        packages[name]=str(dest.relative_to(ROOT))
    files={k:sha(ROOT/k) for k in old['hashes'] if k.startswith(('scripts/','vendor/','research/','benchmarks/'))}
    for f in [*base.glob('*.py'),base/'design.json',*trace.rglob('*.json'),
              ROOT/'benchmarks/material_exchange/study.py',ROOT/'benchmarks/trajectory_value/register_middlegames.py']:
        files[str(f.relative_to(ROOT))]=sha(f)
    jobs=[]
    for c in cases.values():
        for oi,op in enumerate(opponents):
            for rep in range(2):
                for a in range(2):
                    jobs.append(dict(parent=c['index'],opponent=op,repeat=rep,action=a,
                                     seed=design['seedBase']+128*c['index']+16*oi+2*rep))
    pilot=[j for j in jobs if j['parent']==0 and j['repeat']==0]
    rest=[j for j in jobs if j not in pilot]
    random.Random(design['seedBase']).shuffle(rest)
    plan={k:old[k] for k in ('python','nativePython','rosterPlan','branchWallSeconds','wallSeconds','maxSuffixPlies')}
    plan.update(id=design['job'],output='results/'+design['job'],resources=dict(maximumWorkers=48),
        design=str((base/'design.json').relative_to(ROOT)),discovery=design['origins'],seedBase=design['seedBase'],
        cases=cases,jobs=[dict(index=i,**j) for i,j in enumerate(pilot+rest)],opponents=list(opponents),repeats=2,
        defenders=packages,payload=packages['release'],hashes=files,remoteHashes=remote,
        runner='benchmarks/exchange_choice/study.py',registeredAt=datetime.now(timezone.utc).isoformat())
    f=ROOT/'benchmarks/plans'/(design['job']+'.json')
    assert not f.exists()
    save(f,plan)
    print(len(files),len(remote),len(jobs))

if __name__=='__main__':
    with compute_slot('seal terminal exchange protocol'):main()
