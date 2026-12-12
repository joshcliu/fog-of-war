"""Full controller replay qualification on a frozen native draw build."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(p):return json.loads(Path(p).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=['overlay','prepare','contracts','probe']);p.add_argument('--mode')
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path);a=p.parse_args();plan=read(a.plan)
    if a.stage:
        try:
            from benchmarks.misty_repetition import prefill_checks as checks
            if a.stage=='overlay':
                from benchmarks.misty_repetition.prefill_build import prepare
                result=dict(passed=True,changed=prepare(plan))
            elif a.stage=='prepare':result=checks.prepare(plan,a.output)
            elif a.stage=='contracts':result=checks.structural()
            else:result=checks.probe(plan,a.index,a.mode,a.output)
            save(a.output/'result.json',result)
        except BaseException as exc:
            save(a.output/'failure.json',dict(passed=False,error=repr(exc)));raise
        return
    assert read(ROOT/plan['priorGate'])['passed']
    with locked_job(a.plan) as job:
        base=dict(job.env);python=Path(job.runtime['pythonPath'])
        def stage(label,kind,mode='on',index=None):
            native=plan['parentNative'] if mode=='parent' else plan['native']
            source=plan['parentSource'] if mode=='parent' else plan['source']
            job.env=dict(base,PYTHONPATH=os.pathsep.join(map(str,[ROOT/native,ROOT/source/'src',ROOT,ROOT/'vendor/mit-starter'])))
            output=job.out if kind=='prepare' else job.out/label
            command=[python,__file__,'--plan',a.plan.resolve(),'--stage',kind,'--mode',mode,'--output',output]
            if index is not None:command+=['--index',index]
            folder=job.run(label,command,plan['childSeconds'])
            result=read(output/'result.json');assert result['passed'];return result
        stage('overlay','overlay')
        generated={str(f.relative_to(ROOT)):sha(f) for f in (ROOT/plan['source']).rglob('*') if f.is_file() and '__pycache__' not in f.parts}
        save(job.out/'generated-source.json',dict(hashes=generated,protocolSha256=sha(a.plan)))
        stage('prepare','prepare');stage('contracts','contracts')
        results=[]
        for index,case in enumerate(plan['cases']):
            parent=stage(case['id']+'-parent','probe','parent',index)
            off=stage(case['id']+'-off','probe','off',index)
            assert parent['fingerprint']==off['fingerprint'],'Full-turn default-off parity'
            passive=stage(case['id']+'-passive','probe','passive',index)
            on=stage(case['id']+'-on','probe','on',index)
            if case['expectNoChange']:
                assert off['fingerprint']==on['fingerprint'],'No-repeat live parity'
            if case['requiredMarkedDraw']:
                assert 'd6d4' in on['prefill']['expandedActions'],'Certified target line not expanded'
                assert on['prefill']['newDrawNodes']>=1
                assert passive['fingerprint']['values']['d6d4']>.5
                assert on['fingerprint']['values']['d6d4']<=.05,'Known opponent draw remains optimistic'
            results.append(dict(id=case['id'],defaultOffParity=True,
                parent=parent['fingerprint'],passive=passive['fingerprint'],on=on['fingerprint'],repetition=on['repetition'],prefill=on['prefill']))
        one=stage('checkpoint-one','probe','one',len(plan['cases'])-1)
        cancelled=stage('checkpoint-cancel','probe','cancel',len(plan['cases'])-1)
        assert one['fingerprint']==cancelled['fingerprint'],'Completed policy changed on interruption'
        for f,h in generated.items():assert sha(ROOT/f)==h
        save(job.out/'gate.json',dict(passed=True,cases=results,
            interruptedPolicyPreserved=True,realStockfish=True,
            privateReconstructionOutsideTurnBudget=True,fullUnpreparedTimingTested=False,
            defaultEnabled=False,linuxValidated=False,newGames=0,strengthEvidence=False,
            resultHashes={str(f.relative_to(job.out)):sha(f) for f in job.out.rglob('result.json')},
            next='Independent audit, then Linux full-protocol qualification and fresh safety games.'))


if __name__=='__main__':main()
