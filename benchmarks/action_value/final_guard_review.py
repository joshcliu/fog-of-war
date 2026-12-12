"""Posthoc saved-final-guard replay on every consumed test parent.

No actor, model fitting, search, threshold tuning or fresh outcome access.
Unknown third-action returns retain [0,1] bounds rather than dropping a parent.
"""
from collections import Counter,defaultdict
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated/runtime/site-packages'))
import chess
import numpy as np


def main():
    method_path=ROOT/'results/action-value-final-guard-method-2026-11-12-v1.json'
    method=json.loads(method_path.read_text());output=ROOT/method['output']
    assert not output.exists()
    for p,h in method['inputs'].items():
        assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h,p
    rows=json.loads((ROOT/method['testData']).read_text())
    snapshot=json.loads((ROOT/method['snapshot']).read_text())
    assert snapshot['methodSha256']==hashlib.sha256(method_path.read_bytes()).hexdigest()
    guards={r['index']:r for r in snapshot['rows']}
    assert len(rows)==len(guards)==107
    spec=importlib.util.spec_from_file_location('_saved_final_guard',ROOT/method['runtime'])
    runtime=importlib.util.module_from_spec(spec);sys.modules[spec.name]=runtime;spec.loader.exec_module(runtime)
    runtime.ENABLE_KING_GUARD=True
    def finish(record,move):
        runtime.CURRENT=SimpleNamespace(king_guard=deepcopy(record['guard']),
            endpoint=record['endpoint'],digest=record['digest'],
            legal_moves=[chess.Move.from_uci(x) for x in record['legal']])
        try:return runtime.finish_king_guard(chess.Move.from_uci(move)).uci()
        finally:runtime.CURRENT=None
    decisions=[]
    for row in rows:
        item=guards[row['index']];actions=row['features']['actions']
        assert item['actions']==actions and item['legal']==row['features']['private']['legal']
        a,b=(finish(item,m) for m in actions)
        assert a==actions[0],('Guarded baseline is not stable',row['index'],a,actions)
        decisions.append(dict(index=row['index'],group=row['group'],actions=actions,
            baselineStable=True,guardCompleted=bool(item['guard'] and item['guard'].get('completed')),
            finalizedActions=[a,b],alternativeChanged=b!=actions[1],thirdAction=b not in actions))
    def bounds(row,move):
        actions=row['features']['actions']
        if move not in actions:return (0.,1.)
        ys=row['outcomes'][actions.index(move)];total=sum(v for v in ys if v is not None)
        return total/len(ys),(total+sum(v is None for v in ys))/len(ys)
    def mean(values):
        by=defaultdict(list)
        for r,v in zip(rows,values,strict=True):by[r['group']].append(v)
        return sum(sum(v)/len(v) for v in by.values())/len(by)
    baseline=mean([bounds(r,r['features']['actions'][0])[0] for r in rows])
    reports={}
    with np.load(ROOT/method['predictions'],allow_pickle=False) as source:
        assert set(source.files)==set(method['models'])
        for name in method['models']:
            p=source[name];assert p.shape==(107,2) and np.isfinite(p).all()
            choices=(p[:,1]>p[:,0]).astype(int);raw=[];guarded=[];changes=[]
            for row,detail,choice in zip(rows,decisions,choices,strict=True):
                action=detail['actions'][choice];final=detail['finalizedActions'][choice]
                raw.append(bounds(row,action));guarded.append(bounds(row,final))
                if final!=action:changes.append(dict(index=row['index'],proposed=action,final=final,
                    rawReturnBounds=raw[-1],finalReturnBounds=guarded[-1]))
            reports[name]=dict(alternativesChosen=int(choices.sum()),changedProposals=len(changes),
                thirdActions=sum(c['final'] not in guards[c['index']]['actions'] for c in changes),
                rawScore=[mean([v[i] for v in raw]) for i in (0,1)],
                finalizedScoreBounds=[mean([v[i] for v in guarded]) for i in (0,1)],
                finalMinusRawBounds=[mean([a[0]-b[1] for a,b in zip(guarded,raw,strict=True)]),
                                    mean([a[1]-b[0] for a,b in zip(guarded,raw,strict=True)])],
                changes=changes)
    result=dict(passed=True,posthoc=True,parents=len(rows),groups=len({r['group'] for r in rows}),
        guardsComplete=sum(d['guardCompleted'] for d in decisions),
        alternativesRedirected=sum(d['alternativeChanged'] for d in decisions),
        possibleThirdActions=sum(d['thirdAction'] for d in decisions),baselineScore=baseline,
        decisions=decisions,models=reports,inputHashes=method['inputs'],
        snapshotSha256=hashlib.sha256((ROOT/method['snapshot']).read_bytes()).hexdigest(),
        methodSha256=hashlib.sha256(method_path.read_bytes()).hexdigest(),
        noParentsExcluded=True,modelsChanged=False,completeControllerReplay=False,
        freshCorpusOpened=False,strengthEvidence=False,advancementAuthorized=False)
    with output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('decisions','inputHashes')},indent=2))


if __name__=='__main__':main()
