"""Build a separate extension; original bounded and DFS artifacts stay immutable."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_reachability.local import locked_job,save,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    with locked_job(a.plan) as job:
        plan=job.plan;build=ROOT/plan['build'];build.mkdir(parents=True,exist_ok=False);source=build/'crate';source.mkdir()
        origin=ROOT/plan['crate']
        for name in ['Cargo.toml','Cargo.lock','pyproject.toml']:shutil.copyfile(origin/name,source/name)
        shutil.copytree(origin/'src',source/'src')
        shutil.copyfile(ROOT/'benchmarks/misty_state_reuse/cursor.rs',source/'src/dfs_replay.rs')
        shutil.copyfile(ROOT/'benchmarks/misty_reachability/reach.rs',source/'src/reach.rs')
        lib=source/'src/lib.rs';text=lib.read_text();assert text.count('mod bounded;')==1
        text=text.replace('mod bounded;','mod bounded;\nmod dfs_replay;\nmod reach;')
        text=text.replace('m.add_class::<bounded::BoundedBelief>()?;',
            'm.add_class::<bounded::BoundedBelief>()?;\n    m.add_class::<dfs_replay::DepthFirstReplay>()?;\n    m.add_function(wrap_pyfunction!(reach::relaxed_reachable, m)?)?;')
        lib.write_text(text);job.env['CARGO_TARGET_DIR']=str(build/'target')
        python=Path(job.runtime['pythonPath']);job.run('toolchain',['rustc','--version','--verbose'],30)
        job.run('build',[python.parent/'maturin','build','--release','--locked','--offline','--interpreter',python,'--out',build/'wheels'],600,cwd=source)
        wheels=list((build/'wheels').glob('*.whl'));assert len(wheels)==1
        runtime=build/'runtime';runtime.mkdir()
        with zipfile.ZipFile(wheels[0]) as wheel:
            modules=[n for n in wheel.namelist() if n.endswith('.so')];assert len(modules)==1
            native=runtime/Path(modules[0]).name;native.write_bytes(wheel.read(modules[0]))
        save(job.out/'native-manifest.json',dict(path=str(native),sha256=sha(native),wheelSha256=sha(wheels[0]),
            sources={str(p.relative_to(ROOT)):sha(p) for p in source.rglob('*') if p.is_file()},defaultChanged=False))
        prior=job.run('original-dfs-regressions',[python,ROOT/'benchmarks/misty_dfs_replay/checks.py','--native',native,'--seed',plan['seed']],90)
        new=job.run('reachability-regressions',[python,ROOT/'benchmarks/misty_reachability/checks.py','--native',native,'--seed',plan['seed']],120)
        a=json.loads((prior/'stdout.txt').read_text().splitlines()[-1]);b=json.loads((new/'stdout.txt').read_text().splitlines()[-1])
        reuse=job.run('state-reuse-regressions',[python,ROOT/'benchmarks/misty_state_reuse/checks.py','--native',native,'--seed',plan['seed'],'--parent',ROOT/plan['parentNativeManifest']],120)
        c=json.loads((reuse/'stdout.txt').read_text().splitlines()[-1])
        assert a['passed'] and b['passed'] and c['passed'];save(job.out/'gate.json',dict(passed=True,originalDfs=a,reachability=b,stateReuse=c,strengthEvidence=False))


if __name__=='__main__':main()
