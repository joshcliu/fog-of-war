"""Pinned Linux build, parity and parallel actual-private-transition checks."""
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
            assert hasattr(native.EqEngine,'fork_continual')==a.expect_continuation,'Loaded wrong native API'
            save(a.output/'native-identity.json',dict(path=str(Path(native.__file__).resolve()),sha256=sha(native.__file__)))
            if a.stage=='parity':
                from benchmarks.misty_cfr_workspace.checks import baseline_fingerprint
                result=baseline_fingerprint(plan['paritySeed'])
            elif a.stage=='contracts':
                from benchmarks.continual_search.native_probe_v6 import contracts
                result=contracts(plan['contractSeed'])
            else:
                from benchmarks.continual_search.native_probe_v6 import private
                result=private(plan,a.index,a.output)
            save(a.output/'result.json',result)
        except BaseException as e:
            save(a.output/'failure.json',dict(error=repr(e)));raise
        return
    assert plan['status']=='registered'
    from benchmarks.compute_slot import compute_slot
    from benchmarks.misty_issue_combination.parallel_remainder import hardware,schedule
    import benchmarks.sketch5_parallel as parallel
    from benchmarks.continual_search import native_build_v2 as native_build
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
        save(out/'protocol.json',plan)
        def verify():
            observed={p:sha(ROOT/p) for p in plan['hashes']}
            assert observed==plan['hashes'];return observed
        save(out/'inputs-before.json',verify())
        for p,h in plan['remoteHashes'].items():assert sha(ROOT/p)==h
        hw=hardware(plan['resources'],len(plan['cases']));save(out/'hardware.json',hw)
        parallel.LANES=hw['lanes'];os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        native_build.prepare(plan);target=ROOT/plan['build'];python=ROOT/plan['python']
        pinned={}
        for arm in ('parent','candidate'):
            folder=target/arm
            command=['env','CARGO_BUILD_JOBS=4','CARGO_TARGET_DIR='+str(folder/'cargo-target'),
                'CARGO_HOME='+str(ROOT/plan['rustBase']/'cargo'),
                'RUSTUP_HOME='+str(ROOT/plan['rustBase']/'rustup'),
                'PATH='+str(ROOT/plan['rustBase']/'cargo/bin')+os.pathsep+os.environ['PATH'],
                python.parent/'maturin','build','--release','--locked','--offline',
                '--manifest-path',folder/'source/fow_rust/Cargo.toml',
                '--interpreter',python,'--out',folder/'wheels']
            execution=parallel.run_logged(command,out/('build-'+arm),0,timeout=plan['buildSeconds'],slot_fd=fd)
            assert execution['returncode']==0,'Native build failed: '+arm
            native_build.unpack(folder)
            pinned.update({str(p.relative_to(ROOT)):sha(p) for sub in ('source','native')
                for p in (folder/sub).rglob('*') if p.is_file() and '__pycache__' not in p.parts})
        save(out/'build-manifest.json',dict(hashes=pinned,protocolSha256=sha(a.plan),defaultChanged=False))
        binaries=[sha(next((target/arm/'native').rglob('*.so'))) for arm in ('parent','candidate')]
        assert binaries[0]!=binaries[1],'Candidate binary equals parent despite native API addition'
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
        parent=stage('parent-parity','parity','parent');off=stage('candidate-parity','parity')
        assert parent==off,'Default-off native parity failed'
        contract=stage('contracts','contracts');assert contract['passed']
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
        useful=sum(r.get('retainedExpandedNodes',0)>0 for r in results)>=plan['minimumCoveredExpandedCases']
        save(out/'gate.json',dict(completed=True,integrityPassed=True,passed=useful,
            defaultOffParity=True,contractsPassed=True,privateCases=results,
            coveredCases=sum(r['covered'] for r in results),
            continuedExpandedCases=sum(r.get('retainedExpandedNodes',0)>0 for r in results),
            playingPolicy=False,automaticGames=False,strengthEvidence=False,defaultChanged=False,
            limitation='Recorded own actions may differ from the probe choice. Old-tree coverage is partial; new roots and resolving alternate values are not implemented. Uniform weights in solver checks are an oracle fixture, not a resolving policy.'))
        parallel.save(out/'progress.json',dict(status='completed',attempts=rows,passed=useful,
            checkedAt=datetime.now(timezone.utc).isoformat()))


if __name__=='__main__':main()
