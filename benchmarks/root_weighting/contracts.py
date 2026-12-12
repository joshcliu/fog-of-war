"""Failure-admission and child-cleanup checks for the new qualification wrapper."""
import argparse
from copy import deepcopy
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.root_weighting.qualification_study import model_gates,run_stage,read,sha,save


def checks(out):
    spec=dict(modelNames=['raw-a','raw-b'],minimumRelativeHiddenBrierGain=.02,
              minimumPairs=24,minimumContexts=1000,minimumPresentContexts=300)
    analysis=dict(passedExecution=True,privateRedactionPassed=True,truthOnlyPosthoc=True,metrics={})
    for field in ('hiddenBrier','occupiedBrier','presentPlacementNll'):
        values={n:dict(mean=.5) for n in ('uniform','structure')}
        for n in spec['modelNames']:
            values[n]=dict(mean=.48,gainVsuniform=dict(mean=.02,paired95=[.001,.04]),
                          gainVsstructure=dict(mean=.02,paired95=[.001,.04]))
        analysis['metrics'][field]=dict(groups=36,contexts=2000,values=values)
    assert model_gates(spec,analysis)['passed']
    rejected=0
    for name in spec['modelNames']:
        for baseline in ('uniform','structure'):
            for case in ('small-gain','interval-zero','occupied-regression','conditional-nll-regression'):
                v=deepcopy(analysis)
                if case=='small-gain':v['metrics']['hiddenBrier']['values'][name]['gainVs'+baseline]['mean']=.00999
                elif case=='interval-zero':v['metrics']['hiddenBrier']['values'][name]['gainVs'+baseline]['paired95'][0]=0
                elif case=='occupied-regression':v['metrics']['occupiedBrier']['values'][name]['mean']=.500001
                else:v['metrics']['presentPlacementNll']['values'][name]['mean']=.500001
                assert not model_gates(spec,v)['passed'];rejected+=1
    for field,key,value in [('hiddenBrier','groups',23),('hiddenBrier','contexts',999),('presentPlacementNll','contexts',299)]:
        v=deepcopy(analysis);v['metrics'][field][key]=value
        assert not model_gates(spec,v)['passed'];rejected+=1
    malformed=[]
    for key in ('passedExecution','privateRedactionPassed','truthOnlyPosthoc'):
        v=deepcopy(analysis);v[key]=False;malformed.append((spec,v))
    for names in ([],['raw-a'],['raw-a','raw-a']):
        s=deepcopy(spec);s['modelNames']=names;malformed.append((s,analysis))
    for value in (float('nan'),float('inf'),-.1):
        v=deepcopy(analysis);v['metrics']['hiddenBrier']['values']['raw-a']['mean']=value;malformed.append((spec,v))
    for s,v in malformed:
        try:model_gates(s,v)
        except (AssertionError,KeyError):rejected+=1
        else:raise AssertionError('Malformed admission was accepted')
    run_stage([sys.executable,'-c','print("completed")'],out/'child-success',5)
    failures=0
    for name,code,timeout in [('exit','raise SystemExit(7)',5),('timeout','import time; time.sleep(60)',.1)]:
        folder=out/('child-'+name)
        try:run_stage([sys.executable,'-c',code],folder,timeout)
        except (RuntimeError,TimeoutError):pass
        else:raise AssertionError('Child failure was accepted')
        e=read(folder/'execution.json');assert e['failure'] and e['returncode']!=0
        try:os.kill(e['pid'],0)
        except ProcessLookupError:pass
        else:raise AssertionError('Owned child remained alive')
        failures+=1
    return dict(passed=True,rejectedAdmissionCases=rejected,ownedChildFailuresPreserved=failures,
                successChildClosed=True,noModelInference=True,noGameExecution=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        with compute_slot(plan['id']):
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            result=checks(out)
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,sourcePins=len(plan['hashes']))
            save(out/'review.json',result);print(json.dumps(result,indent=2))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));raise
