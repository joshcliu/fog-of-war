"""Publish restricted search trees and forecasts from private historical decisions."""
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_reply_challenge.solve import solve, contracts
from benchmarks.submission_composition.study import read, save, sha


def worker(plan,directory):
    case=read(directory/'private.json')
    risk=case['turns'][-1]['move']
    lines=[]
    for i,t in enumerate(case['turns']):
        lines.extend(t['views'])
        if i+1<len(case['turns']): lines.append('move '+t['move'])
    raw=directory/'trees.jsonl'
    with raw.open('x') as stream:
        subprocess.run([ROOT/plan['output']/'probe',case['side'],risk,case['safe'],ROOT/plan['engine']],
                       input='\n'.join(lines)+'\n',text=True,stdout=stream,check=True)
    reps=[solve(json.loads(line)) for line in raw.read_text().splitlines()]
    assert len(reps)==2 and reps[0]['worlds']==reps[1]['worlds'] and reps[0]['exposed']==reps[1]['exposed']
    save(directory/'decision.json',dict(id=case['id'],risk=risk,safe=case['safe'],replicates=reps,
                                       switch=all(r['favorEscape'] for r in reps),trees=sha(raw)))


def run(path):
    p=read(path);out=ROOT/p['output']
    if len(sys.argv)>2:
        worker(p,Path(sys.argv[2]))
        return
    for f,h in (p['hashes']|p['remoteHashes']).items():assert sha(ROOT/f)==h,f
    out.mkdir(exist_ok=False);save(out/'protocol.json',p)
    contracts()
    with ZipFile(ROOT/p['package']) as archive:
        for name in ('belief.cpp','runtime.hpp','fog_evaluator.hpp'):
            archive.extract('native/'+name,out)
    cpp=Path(__file__).with_name('probe.cpp')
    subprocess.run(['c++','-std=c++17','-O3','-pthread','-I',out/'native',cpp,'-o',out/'probe'],check=True)
    save(out/'build.json',dict(probe=sha(out/'probe'),cpp=sha(cpp),source={p.name:sha(p) for p in (out/'native').iterdir()}))
    cases=read(ROOT/p['packets'])
    assert len({c['id'] for c in cases})==len(cases)==63
    allocation=shared.hardware(p['resources'],32);save(out/'allocation.json',allocation)
    shared.bounded.LANES=allocation['lanes']
    def one(case,lane):
        d=out/'decisions'/case['id'];d.mkdir(parents=True);save(d/'private.json',case)
        result=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,d],d/'worker',lane,timeout=600)
        if result['returncode']: raise RuntimeError((d/'worker/stderr.txt').read_text()[-1000:])
        return dict(id=case['id'],ok=True,sha256=sha(d/'decision.json'))
    def receipt(row):
        with (out/'receipts.jsonl').open('a') as f: print(json.dumps(row),file=f)
        print(row.get('id'),row.get('error',''),flush=True)
    done=shared.schedule(cases,allocation['lanes'],one,receipt)
    save(out/'summary.json',dict(closed=len(done),passed=sum(bool(r['ok']) for r in done),receipts=sha(out/'receipts.jsonl')))
    assert len(done)==63 and all(r['ok'] for r in done)


if __name__=='__main__': run(Path(sys.argv[1]).resolve())
