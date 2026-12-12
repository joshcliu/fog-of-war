"""Isolated Linux qualification of explicit root entries and new informed worlds."""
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
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--stage');ap.add_argument('--index',type=int);ap.add_argument('--output',type=Path)
    ap.add_argument('--candidate',action='store_true');a=ap.parse_args();plan=read(a.plan)
    if a.stage:
        try:
            import fow_rust.fow_rust as native
            assert hasattr(native.EqEngine,'add_informed_root')==a.candidate
            save(a.output/'native-identity.json',dict(path=str(Path(native.__file__).resolve()),sha256=sha(native.__file__)))
            if a.stage=='parity':
                from benchmarks.misty_cfr_workspace.checks import baseline_fingerprint
                result=baseline_fingerprint(plan['paritySeed'])
            elif a.stage=='contracts':
                from benchmarks.continual_search.entry_checks import entry_contracts,native_contracts
                result=dict(passed=True,entries=entry_contracts(),native=native_contracts(plan['contractSeed']))
            else:
                from benchmarks.continual_search.entry_checks import recorded
                result=recorded(plan,a.index,a.output)
            save(a.output/'result.json',result)
        except BaseException as e:
            save(a.output/'failure.json',dict(error=repr(e)));raise
        return
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.continual_search import native_build_v7 as builder
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    import benchmarks.sketch5_parallel as parallel
    assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
        save(out/'protocol.json',plan)
        def verify():
            observed={p:sha(ROOT/p) for p in plan['hashes']}
            assert observed==plan['hashes'];return observed
        save(out/'inputs-before.json',verify())
        hw=hardware(plan['resources'],len(plan['cases']));save(out/'hardware.json',hw)
        parallel.LANES=hw['lanes'];os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        builder.prepare(plan);target=ROOT/plan['build'];python=ROOT/plan['python']
        source=target/'candidate/source/fow_rust/src/lib.rs'
        text=source.read_text();anchor='    // --- solution / snapshot accessors (read-side, for parity + extraction) ---'
        assert text.count(anchor)==1
        source.write_text(text.replace(anchor,(ROOT/plan['resolvePatch']).read_text()+'\n'+(ROOT/plan['entryPatch']).read_text()+'\n'+anchor))
        pins={}
        for arm in ('parent','candidate'):
            folder=target/arm
            command=['env','CARGO_BUILD_JOBS=4','CARGO_TARGET_DIR='+str(folder/'cargo-target'),
                'CARGO_HOME='+str(ROOT/plan['rustBase']/'cargo'),'RUSTUP_HOME='+str(ROOT/plan['rustBase']/'rustup'),
                'PATH='+str(ROOT/plan['rustBase']/'cargo/bin')+os.pathsep+os.environ['PATH'],
                python.parent/'maturin','build','--release','--locked','--offline',
                '--manifest-path',folder/'source/fow_rust/Cargo.toml','--interpreter',python,'--out',folder/'wheels']
            execution=parallel.run_logged(command,out/('build-'+arm),0,timeout=plan['buildSeconds'],slot_fd=fd)
            assert execution['returncode']==0,'Build failed: '+arm
            builder.unpack(folder)
            pins.update({str(p.relative_to(ROOT)):sha(p) for sub in ('source','native')
                         for p in (folder/sub).rglob('*') if p.is_file() and '__pycache__' not in p.parts})
        save(out/'build-manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan),defaultChanged=False))
        assert sha(next((target/'parent/native').rglob('*.so')))!=sha(next((target/'candidate/native').rglob('*.so')))
        def stage(label,kind,arm='candidate',index=None,lane=0):
            folder=target/arm
            path=os.pathsep.join(map(str,[folder/'native',folder/'source/src',ROOT,ROOT/'vendor/mit-starter']))
            command=['env','PYTHONPATH='+path,'PYTHONDONTWRITEBYTECODE=1',python,__file__,
                     '--plan',a.plan.resolve(),'--stage',kind,'--output',out/label]
            if arm=='candidate':command+=['--candidate']
            if index is not None:command+=['--index',index]
            ex=parallel.run_logged(command,out/label,lane,timeout=plan['childSeconds'],slot_fd=fd)
            assert ex['returncode']==0,label+' failed'
            assert ex['peakProcessTreeRssBytes']<plan['resources']['rssGateGiB']*1024**3
            identity=read(out/label/'native-identity.json');module=Path(identity['path'])
            assert module.is_relative_to((folder/'native').resolve())
            assert identity['sha256']==pins[str(module.relative_to(ROOT))]
            return read(out/label/'result.json')
        parent=stage('parent-parity','parity','parent');candidate=stage('candidate-parity','parity')
        assert parent==candidate,'Default-off parity failed'
        contract=stage('contracts','contracts');assert contract['passed']
        attempts=[]
        def run(i,lane):
            result=stage(f'case-{i}','recorded',index=i,lane=lane)
            return dict(index=i,lane=lane,ok=result['passed'])
        def publish(row):
            attempts.append(row);parallel.save(out/'progress.json',dict(status='running',attempts=attempts,
                checkedAt=datetime.now(timezone.utc).isoformat()))
        rows=schedule(list(range(len(plan['cases']))),hw['lanes'],run,publish)
        assert len(rows)==len(plan['cases']) and all(r['ok'] for r in rows)
        results=[read(out/f'case-{i}/result.json') for i in range(len(plan['cases']))]
        save(out/'inputs-after.json',verify());assert all(sha(ROOT/p)==h for p,h in pins.items())
        save(out/'gate.json',dict(completed=True,passed=True,integrityPassed=True,defaultOffParity=True,
            contracts=contract,cases=results,playingPolicy=False,automaticGames=False,strengthEvidence=False,
            limitations=plan['limitations']))
        parallel.save(out/'progress.json',dict(status='completed',attempts=rows,passed=True,
            checkedAt=datetime.now(timezone.utc).isoformat()))


if __name__=='__main__':main()
