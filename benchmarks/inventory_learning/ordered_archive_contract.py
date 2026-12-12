"""Reject live/failed receipts and exercise selection-boundary counterexamples."""
import argparse,copy,json
from pathlib import Path
import sys,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.archive_review import read,sha,comparison
from benchmarks.inventory_learning.ordered_archive_review import require_closed,gates


def run(plan):
    identity='synthetic-closed-study'
    base=dict(processPresent=False,state=dict(id=identity,status='completed',exitCode=0),terminal=dict(failed=False,provenancePassed=True),failedAttempts=[],failure=None)
    require_closed(base,identity)
    variants=[]
    for value in (True,None):
        d=copy.deepcopy(base);d['processPresent']=value;variants.append(d)
    for field,value in [('id','wrong-study'),('status','running'),('status','failed'),('exitCode',1)]:
        d=copy.deepcopy(base);d['state'][field]=value;variants.append(d)
    for field,value in [('failed',True),('provenancePassed',False)]:
        d=copy.deepcopy(base);d['terminal'][field]=value;variants.append(d)
    for field,value in [('terminal',None),('failedAttempts',[dict(ok=False)]),('failure',dict(error='failed'))]:
        d=copy.deepcopy(base);d[field]=value;variants.append(d)
    variants.append(read(ROOT/plan['liveSnapshot']))
    for d in variants:
        try:require_closed(d,identity if d is not variants[-1] else d['state']['id'])
        except AssertionError:pass
        else:raise AssertionError('Accepted a live, unverified or failed study')
    a=[dict(id=str(i),group=g,values=dict(all=x)) for i,(g,x) in enumerate([('a',.2),('a',.3),('b',.4),('c',.5)])]
    b=[dict(id=str(i),group=g,values=dict(all=x)) for i,(g,x) in enumerate([('a',.23),('a',.33),('b',.43),('c',.53)])]
    score=comparison(a,b,'all',plan['seed'],100)
    assert abs(score['gain']-.03)<1e-12 and np.allclose(score['interval95'],[.03,.03],atol=1e-12)
    spec=dict(minimumRelativeBrierImprovement=.02,maximumCpuP95Seconds=.5)
    nll=dict(gain=0.);br={arm:{field:dict(score) for field in ('all','occupied')} for arm in ('raw','forward')}
    relative,checks=gates(spec,nll,br,.5,0,.5);assert all(checks.values()) and abs(relative-.06)<1e-12
    variants=[]
    for arm,field,value in [('forward','all',.0099),('raw','all',-.001),('raw','occupied',-.001),('forward','occupied',-.001)]:
        changed=copy.deepcopy(br);changed[arm][field]['gain']=value;variants.append((nll,changed,0,.5))
    changed=copy.deepcopy(br);changed['forward']['all']['interval95']=[0.,.06];variants.append((nll,changed,0,.5))
    variants.extend([(dict(gain=-.0001),br,0,.5),(nll,br,1,.5),(nll,br,0,.50001)])
    for n,bad,invalid,seconds in variants:assert not all(gates(spec,n,bad,.5,invalid,seconds)[1].values())
    return dict(passed=True,invalidClosedReceiptsRejected=12,selectionCounterexamplesRejected=len(variants),bootstrapConstantGainChecked=True,liveStudyOpened=False,modelOpened=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    with compute_slot(plan['id']):
        for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
        (out/'protocol.json').write_text(json.dumps(plan,indent=2)+'\n')
        try:r=run(plan)
        except BaseException as e:
            (out/'failure.json').write_text(json.dumps(dict(error=repr(e)))+'\n');raise
        for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
        r['seconds']=time.monotonic()-start;(out/'review.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
