"""Private castling partition plus reach correction, gated before new games."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_counterfactual_repair import checks as reach_checks
from benchmarks.misty_castling_key import build,checks


def read(p):return json.loads(Path(p).read_text())


def identity(plan,arm):
    import fow_rust.fow_rust as native
    import fow_chess.cfr.gt_cfr as solver
    runtime=read(ROOT/plan['manifest'])
    pins=runtime['nativeModuleHashes'] if arm=='parent' else read(ROOT/plan['output']/'candidate-manifest.json')['hashes']
    path=str(Path(native.__file__).resolve());assert pins[path]==sha(path)
    source=str(Path(solver.__file__).resolve())
    if arm!='parent':assert pins[source]==sha(source)
    else:assert source==str(ROOT/plan['source']/'src/fow_chess/cfr/gt_cfr.py')
    return dict(nativePath=path,nativeSha256=sha(path),solverPath=source,solverSha256=sha(source))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=('contracts','prepare','native-parity','oracle','kuhn','partition','turn','capture'))
    p.add_argument('--arm',choices=('parent','off','on'));p.add_argument('--seed',type=int)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.stage:
        try:
            ident=None if a.stage in ('contracts','prepare') else identity(plan,a.arm)
            if a.stage=='contracts':result=reach_checks.analytic_contracts()
            elif a.stage=='prepare':result=dict(passed=True,changed=build.prepare(plan))
            elif a.stage=='native-parity':result=reach_checks.parity(plan['nativeParitySeed'])
            elif a.stage=='oracle':result=reach_checks.native_oracle_checks(plan['oracleSeed'])
            elif a.stage=='kuhn':result=reach_checks.kuhn(a.seed,plan['kuhnIterations'],a.index>=2,bool(a.index%2))
            elif a.stage=='partition':result=checks.run(plan['partitionSeed'])
            elif a.stage=='capture':
                from benchmarks.misty_counterfactual_repair.capture_partition import probe
                result=probe(plan,a.index,a.output)
                assert not result['captured'] and not result['error'] and not result['unavailable']
                assert result['before']['worlds']==98 and result['before']['finished'] and not result['before']['truncated']
                row=read(a.output/'decision.json');private=read(ROOT/plan['output']/'private.json')
                from benchmarks.misty_v1_opponents.decision_contract import audit_decision
                from benchmarks.misty_idle_budget.match import audit_idle
                audit_decision(row,private['observations'][-1],'white');audit_idle(row)
                assert not row['error'] and row['move']==result['chosen']
            else:
                from benchmarks.misty_counterfactual_repair.turn import probe
                result=probe(plan,a.arm,a.seed,a.index,a.output)
            result['runtimeIdentity']=ident
            save(a.output/'result.json',result)
        except BaseException as exc:
            save(a.output/'failure.json',dict(passed=False,error=repr(exc)));raise
        return
    prior=read(ROOT/plan['priorGate']);assert prior['passed'] and prior['captured']==1
    with locked_job(a.plan) as job:
        root=ROOT/plan['build'];python=Path(job.runtime['pythonPath']);native={};base_env=dict(job.env)
        from benchmarks.misty_counterfactual_repair.capture_partition import export
        export(plan,job.out)
        def stage(label,kind,arm='parent',seed=None,index=None,timeout=120):
            job.env=dict(base_env)
            paths=[str(ROOT/plan['source']/'src')] if arm=='parent' else [str(root/'native'),str(root/'source/src')]
            job.env['PYTHONPATH']=os.pathsep.join(paths+[str(ROOT)])
            for path,h in native.items():assert sha(path)==h
            cmd=[python,__file__,'--plan',a.plan.resolve(),'--stage',kind,'--arm',arm,'--output',job.out/label]
            if seed is not None:cmd+=['--seed',seed]
            if index is not None:cmd+=['--index',index]
            job.run(label,cmd,timeout)
            for path,h in native.items():assert sha(path)==h
            result=read(job.out/label/'result.json');assert result['passed'],label
            return result
        stage('contracts','contracts');stage('prepare','prepare')
        job.env=dict(base_env,CARGO_TARGET_DIR=str(root/'target'))
        job.run('build',[python.parent/'maturin','build','--release','--locked','--offline',
            '--interpreter',python,'--out',root/'wheels'],plan['buildSeconds'],cwd=root/'source/fow_rust')
        build.unpack(root)
        native={str(p):sha(p) for folder in (root/'native',root/'source') for p in folder.rglob('*') if p.is_file()}
        save(job.out/'candidate-manifest.json',dict(hashes=native,flag='FOW_EQ_CF_REACH=1',
            features=['opponent path reach','fixed-profile accumulated regret','private own-castling history'],
            defaultEnabled=False,parentNative=job.runtime['nativeModuleHashes'],protocolSha256=sha(a.plan)))
        baseline=stage('parity-native-parent','native-parity')
        candidate=stage('parity-native-off','native-parity','off')
        assert baseline['cases']==candidate['cases'],'Default-off native parity failed'
        partition=stage('private-partition','partition','on')
        oracle=stage('exact-oracle','oracle','on')
        kuhn=[stage(f'kuhn-{i}','kuhn','on',plan['kuhnSeed']+i,i,180) for i in range(4)]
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
        captures=[stage(f'private-history-{i}','capture','on',index=i) for i in range(4)]
        hashes={str(p.relative_to(job.out)):sha(p) for p in job.out.rglob('result.json')}
        save(job.out/'gate.json',dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),
            sourcePins=len(plan['hashes']),resultHashes=hashes,partitionControls=partition,
            exactCases=len(oracle['cases']),transactionalRejections=oracle['transactionalRejections'],
            kuhn=kuhn,controllerParities=parities,privateTurns=turns,privateHistory=captures,
            defaultChanged=False,newGames=0,strengthEvidence=False,linuxValidated=False,goalComplete=False,
            next='If passed, separate fresh8-game wire safety and conditional preregistered strength; no automatic games.'))


if __name__=='__main__':main()
