"""Independently reconstruct the selective-child gate from both packages and sealed per-board receipts."""
from collections import Counter
import json
from pathlib import Path
from statistics import mean,median
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.compiled_reach.selective_children import ARCHIVE


def review(plan_path):
    plan=read(plan_path)
    study=ROOT/plan['output']
    assert plan==read(study/'protocol.json')
    remote=read(study/'review.json')
    base=ROOT/plan['baseArchive']
    arm=study/'candidate'/ARCHIVE
    pins={str(plan_path.relative_to(ROOT)):sha(plan_path)}
    for name,h in {**plan['hashes'],**plan['remoteHashes']}.items():
        assert sha(ROOT/name)==h
        pins[name]=h
    with ZipFile(base) as old, ZipFile(arm) as new:
        assert old.namelist()==new.namelist()
        changes=sorted(n for n in old.namelist() if old.read(n)!=new.read(n))
        assert changes==remote['package']['changedFiles'] and len(changes)==7
        assert all(n.endswith(('.py','.json')) for n in changes)
    assert sha(arm)==remote['package']['sha256']
    wire=read(study/'wire-review.json')
    assert wire['counts']['lifetimeFilled']>0 and wire['counts']['lifetimeQueries']>0
    speeds=[];errors=[];gaps=[];cheap_gaps=[];times=Counter();missing=0
    for i,case_name in enumerate(plan['cases']):
        case=ROOT/case_name
        files=[study/f'family-{i:02}-{a}.json' for a in ['control','selective']]
        if i%6==0:files.append(study/f'family-{i:02}-off.json')
        docs=[read(f) for f in files]
        assert all(d['caseHash']==sha(case) for d in docs)
        for f in files:pins[str(f.relative_to(ROOT))]=sha(f)
        left,right=docs[:2]
        boards=read(case)['boards']
        assert len(left['rows'])==len(right['rows'])==len(boards)==8
        speeds.append(left['coldSeconds']/right['coldSeconds'])
        group_errors=[]
        for j,(a,b,spec) in enumerate(zip(left['rows'],right['rows'],boards,strict=True)):
            assert a['fen']==b['fen']==spec['fen']
            v,w=a['moverValues'],b['moverValues'];assert v.keys()==w.keys()
            if len(docs)==3:
                off=docs[2]['rows'][j]
                assert off['moverValues']==v and off['rawMoves']==a['rawMoves']
            best=max(v.values());chosen=min(w,key=lambda m:(-w[m],m));cheap=a['cheap']
            gaps.append(best-v[chosen]);cheap_gaps.append(best-v[min(cheap,key=lambda m:(-cheap[m],m))])
            group_errors.extend(abs(val-w[m]) for m,val in v.items())
            missing+=len(v)-len(a['rawMoves'])
            times.update(control=a['coldSeconds'],selective=b['coldSeconds'])
        errors.append(mean(group_errors))
    stats=dict(speedup=median(speeds),withinBand=mean(x<=.10 for x in gaps),meanAbsoluteValueError=mean(errors),
               meanRegret=mean(gaps),materialRegret=mean(cheap_gaps))
    assert all(abs(remote[k]-v)<1e-12 for k,v in stats.items())
    assert len(gaps)==192 and stats['speedup']>=1.2 and stats['withinBand']>=.9
    assert stats['meanAbsoluteValueError']<=.2 and stats['meanRegret']<stats['materialRegret'] and remote['qualified']
    return dict(passed=True,package=sha(arm),inputs=pins,stats=stats,boards=len(gaps),
                exactTopScore=sum(g==0 for g in gaps),maximumRegret=max(gaps),
                omittedFullReferencePVs=missing,coldSeconds=times,strengthEvidence=False)


if __name__=='__main__':
    with compute_slot('closed selective child audit'):
        save(Path(sys.argv[2]),review(Path(sys.argv[1]).resolve()))
