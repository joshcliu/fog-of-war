"""Rebuild exact combined release and an opt-in expansion-statistics variant."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_expansion_counters.patch_combined import patch, python_hook


def read(p): return json.loads(Path(p).read_text())


def extract(plan, destination):
    archive = ROOT/plan['parentArchive']
    assert sha(archive) == plan['parentSha256']
    destination.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if info.is_dir(): continue
            for prefix, target in (('sources/misty/fow_rust/','source/fow_rust/'),
                                   ('correctness/source/src/','source/src/')):
                if info.filename.startswith(prefix):
                    path = destination/(target+info.filename.removeprefix(prefix))
                    assert path.resolve().is_relative_to(destination.resolve())
                    if '__pycache__' in path.parts or path.suffix == '.pyc': continue
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(z.read(info))
    assert (destination/'source/fow_rust/Cargo.lock').is_file()


def main():
    p=argparse.ArgumentParser(); p.add_argument('--plan',type=Path,required=True); a=p.parse_args()
    plan=read(a.plan)
    assert read(ROOT/plan['mechanismGate'])['passed']
    with locked_job(a.plan) as job:
        build=ROOT/plan['build']; build.mkdir(parents=True,exist_ok=False)
        extract(plan, build/'parent')
        shutil.copytree(build/'parent',build/'candidate')
        lib=build/'candidate/source/fow_rust/src/lib.rs'; lib.write_text(patch(lib.read_text()))
        driver=build/'candidate/source/src/fow_chess/cfr/gt_cfr.py'
        driver.write_text(python_hook(driver.read_text()))
        python=Path(job.runtime['pythonPath'])
        job.run('toolchain',['rustc','--version','--verbose'],30)
        artifacts={}
        for arm in ('parent','candidate'):
            root=build/arm; job.env['CARGO_TARGET_DIR']=str(root/'target')
            job.run('build-'+arm,[python.parent/'maturin','build','--release','--locked','--offline',
                '--interpreter',python,'--out',root/'wheels'],600,cwd=root/'source/fow_rust')
            wheels=list((root/'wheels').glob('*.whl')); assert len(wheels)==1
            with zipfile.ZipFile(wheels[0]) as z:
                for info in z.infolist():
                    path=root/'native'/info.filename
                    assert path.resolve().is_relative_to((root/'native').resolve())
                    if info.is_dir(): continue
                    path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(z.read(info))
            natives=list((root/'native').rglob('*.so')); assert len(natives)==1
            artifacts[arm]=dict(build=str(root.relative_to(ROOT)),native=str(natives[0].relative_to(ROOT)),
                nativeSha256=sha(natives[0]),wheelSha256=sha(wheels[0]),
                hashes={str(f.relative_to(ROOT)):sha(f) for folder in ('source','native')
                        for f in (root/folder).rglob('*') if f.is_file()})
        save(job.out/'native-manifest.json',artifacts)
        results={}
        for mode in ('original','off','on'):
            root=build/('parent' if mode=='original' else 'candidate')
            folder=job.run(mode,[python,ROOT/'benchmarks/misty_expansion_counters/combined_checks.py',
                '--build',root,'--seed',plan['seedStart'],'--mode',mode,'--slot-fd',job.fd,
                '--output',job.out/mode/'result.json'],plan['processSeconds'])
            results[mode]=read(folder/'result.json')
        for key in ('oldCases','reachCases','seedOnce','partition','reachOracle','solverParity'):
            assert results['original'][key]==results['off'][key], 'Default-off mismatch: '+key
        for key in ('seedOnce','partition','reachOracle','solverParity'):
            assert results['original'][key]==results['on'][key], 'Correctness regression: '+key
        on=results['on']
        discovered=sum(c['discovered'] for c in on['reachCases'])
        legacy=sum(c['discoveredInitiallyUndervaluedBranch'] for c in on['oldCases'])
        passed=discovered==6 and legacy==18
        # Source/library identity remains fixed through all child invocations.
        for arm in artifacts.values():
            for name,digest in arm['hashes'].items(): assert sha(ROOT/name)==digest,name
        save(job.out/'gate.json',dict(passed=passed,engineeringPassed=True,defaultOffParity=True,
            combinedCorrectnessPreserved=True,seedOnceEarlyReturns=len(on['earlyReturn']),
            klussCases=len(on['kluss']),reachStressDiscovered=discovered,legacyStressDiscovered=legacy,
            protocolSha256=sha(a.plan),sourcePins=len(plan['hashes']),newGames=0,
            strengthEvidence=False,linuxValidated=False,defaultChanged=False,
            next='Separate private-history controller applicability and safety protocol; no automatic games.'))


if __name__=='__main__':main()
