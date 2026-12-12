"""Qualified native build with a new on-policy continual/cold controller diagnostic."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x') as f:json.dump(x,f,indent=2);f.write('\n')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--expect-continuation',action='store_true');parser.add_argument('--stage');parser.add_argument('--index',type=int);parser.add_argument('--output',type=Path)
    a=parser.parse_args();plan=read(a.plan)
    if a.stage:
        try:
            import fow_rust.fow_rust as native
            assert hasattr(native.EqEngine,'continual_condition')==a.expect_continuation,'Loaded wrong native API'
            save(a.output/'native-identity.json',dict(path=str(Path(native.__file__).resolve()),sha256=sha(native.__file__)))
            if a.stage=='parity':
                from benchmarks.misty_cfr_workspace.checks import baseline_fingerprint
                result=baseline_fingerprint(plan['paritySeed'])
            elif a.stage=='mixed-oracle':
                from benchmarks.continual_search.mixed_checks import checks
                result=checks(plan['oracleSeed'])
            elif a.stage=='condition-contracts':
                from benchmarks.continual_search.condition_checks import contracts
                result=contracts(plan['conditionSeed'])
            elif a.stage=='contracts':
                from benchmarks.misty_resolve_throughout.configuration import configure
                configure(ROOT/plan['stockfish'],enabled=True)
                from benchmarks.continual_search.controller_checks_conditioned import contracts
                result=contracts(plan['contractSeed'])
            else:
                from benchmarks.misty_resolve_throughout.configuration import configure
                configure(ROOT/plan['stockfish'],enabled=True)
                from benchmarks.continual_search.controller_checks_conditioned import episode
                result=episode(plan,a.index,a.output)
            save(a.output/'result.json',result)
        except BaseException as e:
            save(a.output/'failure.json',dict(error=repr(e)));raise
        return
    assert plan['status']=='registered'
    from benchmarks.compute_slot import compute_slot
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.continual_search.resources import hardware,contracts as resource_contracts
    import benchmarks.sketch5_parallel as parallel
    from benchmarks.continual_search import native_build_v7 as native_build
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
        save(out/'protocol.json',plan)
        def verify():
            observed={p:sha(ROOT/p) for p in plan['hashes']}
            assert observed==plan['hashes'];return observed
        save(out/'inputs-before.json',verify())
        for p,h in plan['remoteHashes'].items():assert sha(ROOT/p)==h
        save(out/'placement-contracts.json',resource_contracts())
        hw=hardware(plan['resources'],len(plan['cases']));save(out/'hardware.json',hw)
        parallel.LANES=hw['lanes'];os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        target=ROOT/plan['build'];python=ROOT/plan['python']
        from benchmarks.continual_search.condition_build import build
        pins=build(ROOT,plan,out,fd,parallel)
        pinned=pins
        save(out/'build-manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan),
            extendedFrom=plan['baseManifest'],baseManifestSha256=sha(ROOT/plan['baseManifest']),defaultChanged=False))
        def stage(label,kind,arm='candidate',index=None,lane=0):
            folder=target/arm
            path=os.pathsep.join(map(str,[folder/'native',folder/'source/src',ROOT,ROOT/'vendor/mit-starter']))
            command=['env','PYTHONPATH='+path,'PYTHONDONTWRITEBYTECODE=1',python,__file__,
                '--plan',a.plan.resolve(),'--stage',kind,'--output',out/label]
            if arm=='candidate':command+=['--expect-continuation']
            if index is not None:command+=['--index',index]
            execution=parallel.run_logged(command,out/label,lane,timeout=plan['childSeconds'],slot_fd=fd)
            assert execution['returncode']==0,label+' failed'
            assert execution['peakProcessTreeRssBytes']<plan['resources']['rssGateGiB']*1024**3
            identity=read(out/label/'native-identity.json');module=Path(identity['path'])
            assert module.is_relative_to((folder/'native').resolve())
            assert identity['sha256']==pinned[str(module.relative_to(ROOT))]
            return read(out/label/'result.json')
        failure=None
        try:
            parent=stage('parent-parity','parity','parent');off=stage('candidate-parity','parity')
            assert parent==off,'Default-off native parity failed'
            oracle=stage('mixed-oracle','mixed-oracle');assert oracle['passed']
            contract=stage('contracts','contracts');assert contract['passed']
            condition_contract=stage('condition-contracts','condition-contracts');assert condition_contract['passed']
            attempts=[]
            def play(i,lane):
                result=stage(f'case-{i}','private',index=i,lane=lane)
                return dict(index=i,lane=lane,ok=result['passed'])
            def publish(row):
                attempts.append(row);parallel.save(out/'progress.json',dict(status='running',attempts=attempts,
                    checkedAt=datetime.now(timezone.utc).isoformat()))
            rows=schedule(list(range(len(plan['cases']))),hw['lanes'],play,publish)
            assert len(rows)==len(plan['cases']) and all(r['ok'] for r in rows)
            results=[read(out/f'case-{i}/result.json') for i in range(len(plan['cases']))]
            save(out/'inputs-after.json',verify())
            assert all(sha(ROOT/p)==h for p,h in pinned.items())
            useful=all(r['decisions']>=plan['minimumDecisions'] and
                       (not r['continual'] or r['usefullyReusedDecisions']>=1) for r in results)
            condition_rows=[json.loads(line) for i in range(len(plan['cases']))
                for line in (out/f'case-{i}/condition-audit.jsonl').read_text().splitlines()]
            assert condition_rows and all(row['passed'] for row in condition_rows)
            reference_seconds=sum(row['referenceMedian'] for row in condition_rows)
            native_seconds=sum(row['nativeMedian'] for row in condition_rows)
            speedup=reference_seconds/native_seconds
            effective=useful and len(condition_rows)>=plan['minimumConditionAudits'] and speedup>=plan['minimumConditionSpeedup']
            save(out/'gate.json',dict(completed=True,integrityPassed=True,passed=effective,conditionAudits=len(condition_rows),conditionSpeedup=speedup,conditionContractsPassed=True,
                defaultOffParity=True,contractsPassed=True,mixedOraclePassed=True,episodes=results,
                normalStartupQualified=all(r['normalStartupQualified'] for r in results),onPolicy=True,automaticGames=False,strengthEvidence=False,defaultChanged=False,
                limitation='Native private-conditioning and32768node private on-policy mechanics diagnostic, not strength; paired phase timing is outside game clock. No head-to-head score or reach gifts; simultaneous fixed-profile updates differ from paper alternating schedule. New informed roots and cold restart are declared approximations.'))
            parallel.save(out/'progress.json',dict(status='completed',attempts=rows,passed=effective,
                checkedAt=datetime.now(timezone.utc).isoformat()))
        except BaseException as exc:
            failure=repr(exc)
            save(out/'terminal-failure.json',dict(error=failure))
            parallel.save(out/'progress.json',dict(status='failed',error=failure,checkedAt=datetime.now(timezone.utc).isoformat()))
            raise
        finally:
            observed={p:sha(ROOT/p) for p in plan['hashes']}
            native_observed={p:sha(ROOT/p) for p in pinned}
            save(out/'terminal-hashes.json',dict(inputs=observed,build=native_observed,
                passed=observed==plan['hashes'] and native_observed==pinned,
                checkedAt=datetime.now(timezone.utc).isoformat()))
            assert observed==plan['hashes'] and native_observed==pinned,'Terminal provenance failure'


if __name__=='__main__':main()
