"""Isolated local build/check/simulation runner; never mutates a frozen runtime."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_descendant_search.macos_diagnostic import tree_rss


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):path.write_text(json.dumps(value,indent=2)+'\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    state=dict(status='waiting for compute slot',attempts=[],strengthEvidence=False)
    def record(**kwargs):
        state.update(kwargs,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',state)
    def verify():
        for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
    record()
    try:
        with compute_slot(plan['id']) as fd:
            verify();save(out/'protocol.json',plan)
            manifest=json.loads((ROOT/plan['manifest']).read_text())
            for name,digest in manifest['nativeModuleHashes'].items():assert sha(name)==digest
            snapshot=out/'source-snapshot';snapshot.mkdir()
            for name in plan['hashes']:
                if name.startswith('benchmarks/'):
                    target=snapshot/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,target)
            deadline=time.monotonic()+plan['wallSeconds']
            env=dict(os.environ,CARGO_BUILD_JOBS='2',CARGO_NET_OFFLINE='true',RUSTUP_TOOLCHAIN='stable',
                RAYON_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1',PYO3_PYTHON=manifest['pythonPath'])
            def run(label,command,timeout,cwd=ROOT):
                verify();folder=out/label;folder.mkdir()
                cmd=['nice','-n','10',*[str(v) for v in command]]
                entry=dict(id=label,status='running',command=cmd,cwd=str(cwd));state['attempts'].append(entry)
                record(status='running',active=label);start=time.monotonic();peak=0;error=None
                with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                    child=subprocess.Popen(cmd,cwd=cwd,env=env,stdout=stdout,stderr=stderr,
                        start_new_session=True,pass_fds=(fd,))
                    try:
                        while child.poll() is None:
                            peak=max(peak,tree_rss(child.pid))
                            if peak>6*1024**3:raise RuntimeError('memory limit')
                            if time.monotonic()>min(deadline,start+timeout):raise TimeoutError('wall limit')
                            time.sleep(.2)
                    except BaseException as exc:
                        error=repr(exc)
                        if child.poll() is None:
                            os.killpg(child.pid,signal.SIGTERM)
                            try:child.wait(timeout=5)
                            except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
                    rc=child.wait()
                entry.update(returncode=rc,error=error,seconds=time.monotonic()-start,peakRssBytes=peak,
                    status='completed' if rc==0 and error is None else 'failed');record(active=None)
                assert rc==0 and error is None,'Failed attempt preserved: '+label
                return folder
            if plan['stage']=='build':
                build=ROOT/plan['build'];build.mkdir(parents=True,exist_ok=False)
                source=build/'crate';source.mkdir()
                origin=ROOT/plan['crate']
                for filename in ('Cargo.toml','Cargo.lock','pyproject.toml'):shutil.copyfile(origin/filename,source/filename)
                shutil.copytree(origin/'src',source/'src')
                shutil.copyfile(ROOT/'benchmarks/misty_dfs_replay/cursor.rs',source/'src/dfs_replay.rs')
                lib=source/'src/lib.rs';text=lib.read_text()
                assert text.count('mod bounded;')==1 and text.count('m.add_class::<bounded::BoundedBelief>()?;')==1
                text=text.replace('mod bounded;','mod bounded;\nmod dfs_replay;').replace(
                    'm.add_class::<bounded::BoundedBelief>()?;',
                    'm.add_class::<bounded::BoundedBelief>()?;\n    m.add_class::<dfs_replay::DepthFirstReplay>()?;')
                lib.write_text(text)
                env['CARGO_TARGET_DIR']=str(build/'target')
                maturin=Path(manifest['pythonPath']).parent/'maturin'
                run('toolchain',['rustc','--version','--verbose'],30)
                run('native-build',[maturin,'build','--release','--locked','--offline',
                    '--interpreter',manifest['pythonPath'],'--out',build/'wheels'],600,cwd=source)
                wheels=list((build/'wheels').glob('*.whl'));assert len(wheels)==1
                runtime=build/'runtime';runtime.mkdir()
                with zipfile.ZipFile(wheels[0]) as wheel:
                    members=[n for n in wheel.namelist() if n.endswith('.so')];assert len(members)==1
                    native=runtime/Path(members[0]).name;native.write_bytes(wheel.read(members[0]))
                native_manifest=dict(path=str(native),sha256=sha(native),wheelSha256=sha(wheels[0]),
                    addedClass='DepthFirstReplay',defaultChanged=False,
                    sources={str(f.relative_to(ROOT)):sha(f) for f in source.rglob('*') if f.is_file()})
                save(out/'native-manifest.json',native_manifest)
                folder=run('regressions',[manifest['pythonPath'],ROOT/'benchmarks/misty_dfs_replay/checks.py',
                    '--native',native,'--seed',str(plan['seed'])],60)
                result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]);assert result['passed']
                save(out/'gate.json',result)
            else:
                native_manifest=json.loads((ROOT/plan['nativeManifest']).read_text());native=native_manifest['path']
                assert sha(native)==native_manifest['sha256']
                assert json.loads((ROOT/plan['preflightGate']).read_text())['passed']
                results=[]
                for i,case in enumerate(plan['cases']):
                    inputs=out/(case['id']+'-input.json');save(inputs,case)
                    folder=run(case['id'],[manifest['pythonPath'],ROOT/plan['script'],
                        '--native',native,'--case',inputs,'--output',out/case['id']],plan['caseWallSeconds'])
                    result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]);assert result['passed']
                    save(folder/'summary.json',result);results.append(result)
                evaluation=[r for r in results if r['case']['split']=='evaluation']
                total={arm:dict(histories=sum(r['arms'][arm]['recoveredTurns']>0 for r in evaluation),
                               turns=sum(r['arms'][arm]['recoveredTurns'] for r in evaluation)) for arm in ('bounded','dfs')}
                sustained=any(any(all(p+2*k in r['arms']['dfs']['plies'] for k in range(3))
                    for p in r['arms']['dfs']['plies']) for r in evaluation)
                gate=dict(passed=total['dfs']['histories']>=2 and total['dfs']['turns']>total['bounded']['turns'] and sustained,
                    byArm=total,sustainedThreeTurns=sustained,integrityPassed=True,strengthEvidence=False)
                save(out/'gate.json',gate)
            verify();record(status='completed')
    except BaseException as exc:
        record(status='failed; preserve evidence',error=repr(exc));raise


if __name__=='__main__':main()
