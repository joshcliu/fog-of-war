"""Synthetic end-to-end fit qualification; never opens the fresh game corpus.

Run under benchmarks/compute_slot.py. The synthetic targets, private feature
fixtures and fitted weights are engineering evidence only, never playing models.
The real four-fit architecture, 100 epochs, selection, export and independent
review paths are exercised without admitting or inspecting any fresh outcomes.
"""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.public_policy.learning_data import read,save,sha


def rows(split,offset,count):
    answer=[]
    for j in range(count):
        view=list('?'*64)
        for sq,piece in ((0,'K'),(9,'P'),(18,'p'),(8,'-'),(17,'-')):
            view[sq]=piece
        private=dict(side='white',view=''.join(view),previousView=None,
            memory=''.join(view),ages=[j%9]*64,rights=0,ep=None,
            lastOwnMove='b1b2',clock=180.,ply=24+2*(j%10),
            legal=['a1a2','b2b3','b2c3'])
        signal=float(j%2)
        search=[[signal,.6,.6**.5,.2,.6,.4,.3,.2,1.,1.,0.,signal-.2],
                [1-signal,.4,.4**.5,.2,.6,.4,.3,.2,1.,1.,0.,.8-signal]]
        # Censor one repeated target to exercise interval loss and audit bounds.
        repeats=4 if split=='train' else 16
        outcomes=[[signal]*repeats,[1-signal]*repeats]
        if j==0:outcomes[1][-1]=None
        answer.append(dict(index=offset+j,group=f'{split}-{j//2}',
            features=dict(private=private,actions=['b2b3','b2c3'],search=search),
            outcomes=outcomes))
    return answer


def worker(args):
    out=args.output.resolve();accesses=[];started=time.monotonic()
    test=out/'data/test.json'
    def guard(event,values):
        if event!='open' or not isinstance(values[0],(str,bytes,os.PathLike)):return
        path=Path(os.fsdecode(values[0])).resolve()
        if any(s in str(path) for s in ('sketch5-action-value-corpus-','sketch5-paired-advantage-corpus-')):
            raise AssertionError('Engineering check attempted to read a fresh corpus')
        if path==test:
            assert args.mode!='train','Fit attempted to open test data'
            assert (out/'selected-before-test.json').is_file(),'Test opened before validation seal'
            accesses.append(str(path.relative_to(ROOT)))
    sys.addaudithook(guard)
    if args.mode=='leak-probe':
        try:read(test)
        except AssertionError as exc:
            assert str(exc)=='Test opened before validation seal'
            save(out/'access-control.json',dict(passed=True,rejectedUnsealedTest=True));return
        raise AssertionError('Test access guard failed')
    plan=read(out/'protocol.json')
    if args.mode=='train':
        from benchmarks.paired_advantage.fit import train
        train(plan,args.arm,args.seed,out/f'{args.arm}-{args.seed}','cpu')
        assert not accesses
    elif args.mode=='evaluate':
        from benchmarks.paired_advantage.fit import evaluate
        evaluate(plan,out);assert accesses
    else:
        from benchmarks.paired_advantage import learning_review
        result=learning_review.audit(plan,out)
        assert result['passed'] and result['checkpoints']==400 and result['selectedWeightReplays']==4
        save(out/'prediction-review.json',result)
        # Corrupt only an in-memory copy. Canonical fixture evidence is immutable.
        original=learning_review.read
        def corrupted(path):
            value=original(path)
            if Path(path)==out/'selected-before-test.json':
                value=deepcopy(value);first=next(iter(value));value[first]['epoch']+=1000
            return value
        learning_review.read=corrupted
        try:learning_review.audit(plan,out)
        except AssertionError:rejected=True
        else:rejected=False
        finally:learning_review.read=original
        assert rejected,'Independent audit accepted a corrupted selection'
        save(out/'selection-negative-control.json',dict(passed=True,corruptedSelectionRejected=True))
    save(out/f'access-{args.mode}-{args.arm or "all"}-{args.seed or 0}.json',
        dict(passed=True,mode=args.mode,testReads=accesses,freshCorpusOpened=False,
             seconds=time.monotonic()-started))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--mode',choices=('train','evaluate','review','leak-probe'))
    ap.add_argument('--arm',choices=('absolute','paired'));ap.add_argument('--seed',type=int)
    args=ap.parse_args()
    if args.mode:return worker(args)
    out=args.output.resolve();out.mkdir(exist_ok=False);start=time.monotonic()
    inputs=['benchmarks/paired_advantage/fit.py','benchmarks/action_value/model.py',
        'benchmarks/paired_advantage/metrics.py','benchmarks/paired_advantage/objective.py','benchmarks/action_value/features.py',
        'benchmarks/paired_advantage/learning_review.py','benchmarks/paired_advantage/learning_contracts.py',
        'benchmarks/public_policy/learning_data.py','benchmarks/public_policy/learning_model.py']
    pins={p:sha(ROOT/p) for p in inputs};save(out/'inputs-before.json',pins)
    teacher='results/sketch5-public-policy-model-2026-11-12-v1/current-95110001/epoch-36.pt'
    assert sha(ROOT/teacher)=='9f8d82607d6be464f19a183c181adc70f5c3282a5aa1a501e61ed625c59f763b'
    learning=dict(teacher=dict(checkpoint=teacher,sha256=sha(ROOT/teacher)),
        seeds=[1297001,1297002],epochs=100,batchParents=64,learningRate=.001,
        weightDecay=.01,gradientCap=1.,bootstrapSeed=1297991,requiredGapMseRatio=.95,requiredGainOverAbsolute=.01,
        requiredScoreGain=.03,latencySingleP95Milliseconds=10,latencyBatch32P95Milliseconds=50)
    plan=dict(output=str(out.relative_to(ROOT)),learning=learning,syntheticOnly=True,
        strengthEvidence=False,trainingCorpusAdmitted=False)
    save(out/'protocol.json',plan);data=out/'data';data.mkdir();counts={}
    for split,offset,count in [('train',0,72),('validation',100,32),('test',200,32)]:
        values=rows(split,offset,count);save(data/f'{split}.json',values)
        counts[split]=dict(parents=count,groups=len({r['group'] for r in values}))
    save(out/'data-review.json',dict(trainingAdmitted=True,syntheticOnly=True,counts=counts,
        files={s:sha(data/f'{s}.json') for s in counts}))
    def run(mode,arm=None,seed=None,destination=out):
        label=f'{mode}-{arm or "all"}-{seed or 0}'
        command=[sys.executable,'-B',str(Path(__file__).resolve()),'--mode',mode,'--output',str(destination)]
        if arm:command+=['--arm',arm,'--seed',str(seed)]
        with (out/f'{label}.stdout').open('x') as stdout,(out/f'{label}.stderr').open('x') as stderr:
            completed=subprocess.run(command,cwd=ROOT,stdout=stdout,stderr=stderr,timeout=180,
                env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES=''))
        save(out/f'{label}.execution.json',dict(ok=completed.returncode==0,returncode=completed.returncode,command=command))
        assert completed.returncode==0,label
    failure=None
    try:
        leak=out/'access-probe';leak.mkdir();run('leak-probe',destination=leak)
        for arm in ('absolute','paired'):
            for seed in learning['seeds']:
                folder=out/f'{arm}-{seed}';folder.mkdir();run('train',arm,seed)
                save(folder/'execution.json',dict(ok=True,syntheticOnly=True))
        run('evaluate');run('review')
        assert all(sha(ROOT/p)==h for p,h in pins.items())
    except BaseException as exc:
        failure=repr(exc);raise
    finally:
        save(out/'result.json',dict(passed=failure is None,failure=failure,syntheticOnly=True,
            freshCorpusOpened=False,realDataModelsTrained=False,strengthEvidence=False,
            seconds=time.monotonic()-start))
    print(json.dumps(read(out/'result.json'),indent=2))


if __name__=='__main__':main()
