"""Continue from verified fork artifacts; run the A/A control on the known fork."""
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.overflow_fork.study import shared, summarize


def run(path):
    p=json.loads(path.read_text());out=ROOT/p['output'];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    for f,expected in (p['hashes']|p['remoteHashes']).items():
        assert shared.sha(ROOT/f)==expected,f
    prior=ROOT/p['previous']
    os.link(prior/'fork-host',out/'fork-host')
    controls=[json.loads(l) for l in (prior/'completed.jsonl').read_text().splitlines()]
    parity=next(r for r in controls if r['stage']=='parity')
    unequal=next(r for r in controls if r['ok'] and r.get('triggered'))
    assert parity['ok'] and parity['plies']==8 and unequal['small']!=unequal['large']
    alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    shared.bounded.LANES=alloc['lanes'];shared.save(out/'allocation.json',alloc)
    def one(spec,lane):
        dest=out/spec['stage']/str(spec['seed']);dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/'spec.json',spec)
        receipt=shared.bounded.run_logged([sys.executable,'-Bu','benchmarks/overflow_fork/family.py',path,dest/'spec.json'],
                                         dest/'worker',lane,timeout=5400)
        if receipt['returncode']:
            return dict(ok=False,**spec,error=(dest/'worker/stderr.txt').read_text()[-1800:])
        return json.loads((dest/'score.json').read_text())
    def publish(row):
        with (out/'completed.jsonl').open('a') as f: print(json.dumps(row),file=f)
        print(row.get('stage'),row.get('seed'),'fork' if row.get('triggered') else 'closed',
              row.get('error',''),flush=True)
    fields=('stage','seed','cap','small','large','rounds','roots','limit','after')
    spec={k:unequal[k] for k in fields};spec['large']=spec['small']
    equal=one(spec,0);publish(equal)
    assert equal['ok'] and equal['triggered']
    assert all(equal['checkpoint'][k]==unequal['checkpoint'][k] for k in ('ply','fen','signature','focal'))
    shared.save(out/'preflight.json',dict(frozenParity=parity,unequal=unequal,equal=equal,prior=prior.name))
    origins=[dict(stage='origins',seed=s,cap=4000000,small=262144,large=524288,rounds=0,roots=256,limit=800)
             for s in range(p['firstSeed'],p['firstSeed']+p['origins'])]
    print('Validated fork. Starting',len(origins),'fresh origins on',len(alloc['lanes']),'CPU lanes.',flush=True)
    rows=shared.schedule(origins,alloc['lanes'],one,publish)
    assert len(rows)==len(origins) and all(r['ok'] for r in rows),'Inspect failed origin; preserve partials.'
    shared.save(out/'summary.json',summarize(rows))


if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    run(ap.parse_args().plan.resolve())
