"""Compare when material is counted on identical sealed private continuation groups."""
from math import tanh
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.rook_line import material
from benchmarks.strategic_options.survey import HERE,model_paths
from benchmarks.strategic_options.verify import ending,reply_edges
from benchmarks.submission_composition.study import read,sha


def main():
    spec=read(HERE/'reply-material-design.json')
    out=ROOT/'results'/spec['id'];out.mkdir(exist_ok=False)
    write_new(out/'protocol.json',spec)
    old_local=ROOT/'results/local-strategic-options-fast-2026-11-17-v1'
    ref=Options(old_local/'fast-options.so',*model_paths())
    old_source=(HERE/'options.cpp').read_text()
    start=old_source.index('double leaf(');end=old_source.index('struct Group {',start)
    new=out/'reply-material.cpp'
    new.write_text(old_source[:start]+(HERE/'reply_material.hpp').read_text()+old_source[end:])
    library=out/'reply-material.so'
    subprocess.run(['c++','-O3','-std=c++17','-shared','-fPIC','-I',HERE,new,'-o',library],check=True)
    candidate=Options(library,*model_paths())
    # Compare native conditional optimization with an independent referee calculation.
    from benchmarks.strategic_options import verify
    from unittest.mock import patch
    def reply_leaf(b,hero,odds,head):
        value=ending(b,hero)
        if value is not None:return value
        score=0.
        for m,w in reply_edges(b,odds,head):
            b.push(m)
            value=ending(b,hero)
            score+=w*(value if value is not None else .65*tanh(material(b,hero)/8))
            b.pop()
        return score
    with patch.object(verify,'leaf',reply_leaf):
        oracle=verify.mechanics(candidate)
    write_new(out/'mechanics.json',oracle)
    diagnostic=ROOT/'results/local-strategic-options-commit-audit-2026-11-17-v1/rook-branch.json'
    rook=read(diagnostic);folder=ROOT/rook['game']
    import json
    rows={r['ply']:r for r in map(json.loads,(folder/'candidate.jsonl').read_text().splitlines())}
    frames=read(folder/'replay.json')['frames']
    row=rows[rook['firstPly']];ply=row['ply'];view=frames[ply]['black']
    group='|'.join(frames[j]['black'] for j in [ply+1,ply+2])
    dev=[]
    for engine in (ref,candidate):
        t=monotonic()
        result,reason=engine.evaluate(row['roots'],view,rook['first'],t+8.)
        assert reason=='complete'
        chosen,mass=result['byView'][group]
        assert abs(mass-rook['observationMass'])<1e-9
        dev.append(dict(followup=chosen,mass=mass,seconds=monotonic()-t))
    assert dev[0]['followup']==rook['followup']
    write_new(out/'development.json',dev)
    details=[]
    fixtures=read(ROOT/'benchmarks/plans/sketch5-strategic-options-fast-2026-11-17-rc1.json')['fixtures']
    for n in fixtures:
        fx=read(ROOT/n);r=fx['row'];args=(r['roots'],fx['view'],fx['chosen'])
        original,_=ref.evaluate(*args,monotonic()+8.)
        t=monotonic();new,reason=candidate.evaluate(*args,t+8.);elapsed=monotonic()-t
        assert reason=='complete' and original['byView'].keys()==new['byView'].keys()
        changed=total=0.
        for k,(act,w) in original['byView'].items():
            other,mass=new['byView'][k]
            assert abs(mass-w)<1e-12
            total+=w;changed+=w*(other!=act)
        t=monotonic();quick,status=candidate.evaluate(*args,t+.25);timed=monotonic()-t
        details.append(dict(fixture=n,groups=len(new['byView']),changedConditionalMass=changed/total if total else 0.,
                            fixedSeconds=elapsed,budgetSeconds=timed,finishedInBudget=bool(quick and timed<=.26),status=status))
    files=[Path(__file__),HERE/'options.cpp',HERE/'reply_material.hpp',HERE/'reply-material-design.json',HERE/'verify.py',
           ROOT/'native/belief.cpp',ROOT/'benchmarks/contextual_search/history.cpp',diagnostic,folder/'replay.json',
           folder/'candidate.jsonl',*model_paths(),*[ROOT/n for n in fixtures],old_local/'fast-options.so',library]
    write_new(out/'pins.json',{str(f.relative_to(ROOT)):sha(f) for f in files})
    med=median(r['changedConditionalMass'] for r in details);fast=sum(r['finishedInBudget'] for r in details)
    results=dict(development=dev,positions=len(details),finishedInBudget=fast,medianPolicyMassChanged=med,
                 medianFixedSeconds=median(r['fixedSeconds'] for r in details),
                 passed=dev[0]['followup']!=dev[1]['followup'] and fast==len(details) and med>=.10,details=details)
    write_new(out/'review.json',results)
    print({k:v for k,v in results.items() if k!='details'})


if __name__=='__main__':
    with compute_slot('compare material value after every modeled defense on sealed plans'):
        main()
