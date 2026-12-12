"""Admission arithmetic and stop classification; no bots or model fitting."""
import argparse
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.action_value.capacity_completion import classify,record_stops
from benchmarks.action_value.audit import save

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    a.output.mkdir(exist_ok=False)
    source=ROOT/'results/sketch5-action-value-failure-2026-11-12-v2/decision-detail.json';d=json.loads(source.read_text())
    row=d['row'];stops=d['interruptions'];sizes=d['liveTreeSizes'];limit=d['treeLimit']
    accepted=classify(row,stops,sizes,tree_limit=limit);assert accepted['stop']=='tree_capacity' and accepted['completedIterations']==96
    controls=[]
    def reject(name,r=row,s=stops,z=sizes):
        try:classify(r,s,z)
        except AssertionError:controls.append(name)
        else:raise AssertionError('Accepted invalid completion: '+name)
    reject('deadline',s=[dict(message='whole-turn search deadline',phase='search')])
    reject('missing reason',s=[])
    reject('multiple stops',s=stops*2)
    reject('not at capacity',z=[6000,5900])
    reject('over capacity',z=[8193,8000])
    for name,key,value in [('error','error','bad search'),('no checkpoint','completedPolicyRetained',False),
        ('no completed iterations','iterations',0),('depleted belief','currentWorlds',0),
        ('time overrun','decisionSeconds',20.2),('partial update','enumerationComplete',False)]:
        r=deepcopy(row);r[key]=value;reject(name,r=r)
    r=deepcopy(row);r['uci']['stops']=1;reject('unfinished UCI',r=r)
    # A complete ordinary solve remains admissible.
    prior=[json.loads(x) for x in (source.parent/'actor/diagnostic-play.jsonl').read_text().splitlines()][-2]
    ordinary=classify(prior['row'],prior['interruptions'],prior['liveTreeSizes']);assert ordinary['stop']=='iterations'
    class Stop(RuntimeError):pass
    runtime=SimpleNamespace(BudgetExpired=Stop,CURRENT=SimpleNamespace(phase='search'))
    before=Stop.__init__
    with record_stops(runtime) as recorded:
        try:raise Stop('bounded tree capacity')
        except Stop as error:assert str(error)=='bounded tree capacity'
    assert Stop.__init__==before and recorded==stops
    pins={}
    for n in ('capacity_completion','capacity_actor','capacity_contracts'):
        p=ROOT/'benchmarks/action_value'/f'{n}.py';ast.parse(p.read_text());pins[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
    result=dict(passed=True,acceptedCapacity=accepted,acceptedOrdinary=ordinary,negativeControls=controls,
        exceptionIdentityAndFlowPreserved=True,sourceHashes=pins,inputSha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        actorExecuted=False,controllerRestorationQualified=False,newCorpusLaunched=False,strengthEvidence=False)
    save(a.output/'result.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':main()
