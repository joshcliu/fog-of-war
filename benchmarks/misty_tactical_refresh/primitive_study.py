"""Build and validate the unwired depth-refresh transaction on locked Linux."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate,run_logged,save,sha
from benchmarks.misty_catastrophe_shortcircuit.release import extract
from benchmarks.misty_tactical_refresh.patch import patch


def read(path):return json.loads(Path(path).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    a=p.parse_args();plan=read(a.plan)
    assert plan['status']=='registered' and plan['primitiveOnly'] and not plan['automaticGameLaunch']
    state=read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert state['status']=='completed' and state['exitCode']==0
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
        save(out/'protocol.json',plan);progress=dict(attempts=[]);pins={}
        end=time.monotonic()+plan['wallSeconds']
        def record(**kw):
            progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
        def verify():
            for name,digest in {**plan['hashes'],**pins}.items():assert sha(ROOT/name)==digest,name
        try:
            verify();save(out/'hardware.json',hardware_gate())
            for name in plan['hashes']:
                if name.startswith('benchmarks/') and name.endswith(('.py','.rs.inc')):
                    target=out/'source-snapshot'/name;target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(ROOT/name,target)
            pins.update(extract(plan))
            build=ROOT/plan['build'];crate=build/'crate'
            shutil.copytree(build/'parent/source/fow_rust',crate)
            source=crate/'src/lib.rs';source.write_text(patch(source.read_text(),plan['nativeSourceSha256']))
            changed=[str(f.relative_to(crate)) for f in crate.rglob('*') if f.is_file()
                and sha(f)!=sha(build/'parent/source/fow_rust'/f.relative_to(crate))]
            assert changed==['src/lib.rs']
            pins.update({str(f.relative_to(ROOT)):sha(f) for f in crate.rglob('*') if f.is_file()})
            python=Path(read(ROOT/plan['manifest'])['python'])
            admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            def run(label,command,seconds):
                verify();record(status='waiting for host readiness',pending=label,active=None)
                admission.wait(label);remaining=end-time.monotonic();assert remaining>0
                attempt=dict(label=label,status='running');progress['attempts'].append(attempt)
                record(status='running',active=label,pending=None)
                try:
                    result=run_logged(command,out/label,0,timeout=min(seconds,remaining),slot_fd=fd)
                    attempt.update(**result,status='completed' if result['returncode']==0 else 'failed')
                except BaseException as error:attempt.update(status='failed',error=repr(error));raise
                finally:record(active=None)
                verify()
                assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3,label
            toolchain=ROOT/'.build/misty-5ba2c31-v1'
            env=['env',f'CARGO_HOME={toolchain}/cargo',f'RUSTUP_HOME={toolchain}/rustup',
                'CARGO_BUILD_JOBS=2','RAYON_NUM_THREADS=4','OPENBLAS_NUM_THREADS=1','MALLOC_ARENA_MAX=2',
                f'CARGO_TARGET_DIR={build}/target',f'PATH={toolchain}/cargo/bin:{python.parent}:'+os.environ['PATH']]
            run('build',[*env,python.parent/'maturin','build','--release','--locked','--offline',
                '--manifest-path',crate/'Cargo.toml','--interpreter',python,'--out',build/'wheels'],plan['buildSeconds'])
            wheels=list((build/'wheels').glob('*.whl'));assert len(wheels)==1
            native=build/'native';native.mkdir()
            with zipfile.ZipFile(wheels[0]) as wheel:
                assert all((native/n).resolve().is_relative_to(native.resolve()) for n in wheel.namelist())
                wheel.extractall(native)
            assert len(list(native.rglob('*.so')))==1
            pins.update({str(f.relative_to(ROOT)):sha(f) for f in native.rglob('*') if f.is_file()})
            save(out/'manifest.json',dict(hashes=pins,wheelSha256=sha(wheels[0]),changedFiles=changed,
                adapterWired=False,defaultChanged=False,primitiveOnly=True))
            reports={}
            for label,stage,directory in [('contracts','contracts',native),
                    ('original','parity',build/'parent/native'),('added-api-off','parity',native)]:
                run(label,[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,
                    ROOT/'benchmarks/misty_tactical_refresh/contracts.py','--native',directory,
                    '--stage',stage,'--seeds',*plan['seeds'],'--output',out/label/'result.json'],plan['processSeconds'])
                reports[label]=read(out/label/'result.json');assert reports[label]['passed']
            assert reports['original']==reports['added-api-off'],'Uncalled API changed baseline behavior'
            verify();assert len(progress['attempts'])==4
            save(out/'gate.json',dict(passed=True,primitiveGatePassed=True,defaultOffParity=True,
                pureChecks=len(reports['contracts']['pure']),native=reports['contracts']['native'],
                parityCases=len(plan['seeds']),adapterWired=False,uciEngineValidated=False,
                newGames=0,strengthEvidence=False,automaticGameLaunch=False,defaultChanged=False,
                next='Separate real-UCI and full-controller integration preflight with fresh seeds; no games admitted.'))
            record(status='completed; unwired primitive only',primitiveGatePassed=True)
        except BaseException as error:
            record(status='failed; preserve evidence',error=repr(error),active=None);raise


if __name__=='__main__':main()
