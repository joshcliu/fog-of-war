"""Preregistered local native correction: isolated build, oracles, parity, turns."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_counterfactual_repair import build, checks


def read(path):return json.loads(Path(path).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=('contracts','prepare','native-parity','oracle','kuhn','turn'))
    p.add_argument('--arm',choices=('parent','off','on'));p.add_argument('--seed',type=int)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.stage:
        try:
            if a.stage=='contracts':result=checks.analytic_contracts()
            elif a.stage=='prepare':result=dict(passed=True,changed=build.prepare(plan))
            elif a.stage=='native-parity':result=checks.parity(plan['nativeParitySeed'])
            elif a.stage=='oracle':result=checks.native_oracle_checks(plan['oracleSeed'])
            elif a.stage=='kuhn':result=checks.kuhn(a.seed,plan['kuhnIterations'],a.index>=2,bool(a.index%2))
            else:
                from benchmarks.misty_counterfactual_repair.turn import probe
                result=probe(plan,a.arm,a.seed,a.index,a.output)
            save(a.output/'result.json',result)
        except BaseException as exc:
            save(a.output/'failure.json',dict(passed=False,error=repr(exc)));raise
        return
    prior=read(ROOT/plan['priorGate']);assert prior['passed'] and prior['hypothesisSupported']
    with locked_job(a.plan) as job:
        root=ROOT/plan['build'];python=Path(job.runtime['pythonPath']);native={}
        source=ROOT/plan['source']
        base_env=dict(job.env)
        def stage(label,kind,arm='parent',seed=None,index=None,timeout=120):
            job.env=dict(base_env)
            paths=[str(source/'src')] if arm=='parent' else [str(root/'native'),str(root/'source/src')]
            job.env['PYTHONPATH']=os.pathsep.join(paths+[str(ROOT)])
            for path,h in native.items():assert sha(path)==h
            cmd=[python,__file__,'--plan',a.plan.resolve(),'--stage',kind,'--arm',arm,'--output',job.out/label]
            if seed is not None:cmd+=['--seed',seed]
            if index is not None:cmd+=['--index',index]
            job.run(label,cmd,timeout)
            for path,h in native.items():assert sha(path)==h
            result=read(job.out/label/'result.json');assert result['passed'],label
            return result
        stage('contracts','contracts')
        stage('prepare','prepare')
        job.env=dict(base_env,CARGO_TARGET_DIR=str(root/'target'))
        job.run('build',[python.parent/'maturin','build','--release','--locked','--offline',
            '--interpreter',python,'--out',root/'wheels'],plan['buildSeconds'],cwd=root/'source/fow_rust')
        build.unpack(root)
        native={str(p):sha(p) for folder in (root/'native',root/'source') for p in folder.rglob('*') if p.is_file()}
        save(job.out/'candidate-manifest.json',dict(hashes=native,flag='FOW_EQ_CF_REACH=1',
            defaultEnabled=False,parentNative=job.runtime['nativeModuleHashes'],
            protocolSha256=sha(a.plan),nativeSourceChanged=['fow_rust/src/lib.rs','src/fow_chess/cfr/gt_cfr.py']))
        baseline=stage('parity-native-parent','native-parity')
        candidate=stage('parity-native-off','native-parity','off')
        assert baseline==candidate,'Default-off native parity failed'
        oracle=stage('exact-oracle','oracle','on')
        convergences=[stage(f'kuhn-{i}','kuhn','on',plan['kuhnSeed']+i,i,180) for i in range(4)]
        parities=[]
        for i in range(2):
            seed=plan['turnParitySeed']+i
            parent=stage(f'turn-parity-{i}-parent','turn','parent',seed)
            off=stage(f'turn-parity-{i}-off','turn','off',seed)
            assert parent['fingerprint']==off['fingerprint'],'Default-off controller parity failed'
            on=stage(f'turn-parity-{i}-on','turn','on',seed)
            parities.append(dict(seed=seed,parent=parent,off=off,on=on))
        turns=[]
        for i,case in enumerate(plan['cases']):
            arms=('parent','on') if i%2==0 else ('on','parent')
            pair={arm:stage(f'private-turn-{i}-{arm}','turn',arm,plan['turnSeed']+i,i) for arm in arms}
            turns.append(dict(index=i,id=case['id'],**pair))
        # Seal every result before recording the gate. No test-tuning/game stage.
        result_hashes={str(p.relative_to(job.out)):sha(p) for p in job.out.rglob('result.json')}
        save(job.out/'gate.json',dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),
            sourcePins=len(plan['hashes']),resultHashes=result_hashes,exactCases=len(oracle['cases']),
            transactionalRejections=oracle['transactionalRejections'],kuhn=convergences,
            controllerParities=parities,privateTurns=turns,defaultChanged=False,
            newGames=0,strengthEvidence=False,linuxValidated=False,goalComplete=False,
            next='If passed, preregister separate full-wire safety and strength; no automatic games.'))


if __name__=='__main__':main()
