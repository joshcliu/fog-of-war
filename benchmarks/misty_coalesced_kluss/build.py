"""Create an isolated verified upstream copy plus the opt-in candidate patch."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_bridge.install import extract_regular, sha


def replace(path, before, after, count=1):
    s = path.read_text()
    if s.count(before) != count:
        raise ValueError(f'upstream patch anchor mismatch: {path}: {before[:80]!r} ({s.count(before)})')
    path.write_text(s.replace(before, after))


def patch(source):
    from benchmarks.misty_deadline_contract.build import patch as parent_patch
    from benchmarks.misty_coalesced_kluss.patch import patch as native_patch
    parent_patch(source)
    native_patch(source/'fow_rust/src/lib.rs')
    runtime=source/'src/fow_bounded.py'
    replace(runtime, '        attr = getattr(self.engine, name)',
        '        attr = getattr(self.engine, "set_kluss_keep_from_coalesced" if ENABLE_COALESCED_KLUSS and name == "set_kluss_keep_from" else name)')
    runtime.write_text(runtime.read_text()+'\n# Opt-in exact knowledge-distance scan optimization.\nENABLE_COALESCED_KLUSS = False\n')


def main():
    out=Path(sys.argv[1]).absolute();out.mkdir(parents=True,exist_ok=False)
    archive=ROOT/'benchmarks/misty_bridge/upstream-5ba2c31.tar.gz'
    if sha(archive)!='648761e3d8b7ca0186c1ce42545b53d16d6ec738b44ca40d8f2e09651dd4c0f7':
        raise ValueError('upstream archive changed')
    source=out/'source';source.mkdir();extract_regular(archive,source);patch(source)
    old=ROOT/'.build/misty-5ba2c31-v1'
    env=dict(os.environ,CARGO_HOME=str(old/'cargo'),RUSTUP_HOME=str(old/'rustup'),
        CARGO_BUILD_JOBS='2',RAYON_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1',MALLOC_ARENA_MAX='2')
    venv=out/'venv';python=venv/'bin/python';uv=shutil.which('uv')
    subprocess.run([uv,'venv','--python',str(old/'venv/bin/python'),str(venv)],env=env,check=True)
    subprocess.run([uv,'pip','install','--python',str(python),'-r',str(source/'requirements.lock'),
        '-e',str(source),'maturin==1.15.0'],env=env,check=True)
    env['VIRTUAL_ENV']=str(venv);env['PATH']=str(venv/'bin')+os.pathsep+str(old/'cargo/bin')+os.pathsep+env['PATH']
    subprocess.run([str(venv/'bin/maturin'),'develop','--release','--locked'],cwd=source/'fow_rust',env=env,check=True)
    sf=old/'stockfish-release/stockfish/stockfish-ubuntu-x86-64-avx2'
    modules=json.loads(subprocess.check_output([str(python),'-c',
        'import fow_rust,json;from pathlib import Path;print(json.dumps([str(p) for p in Path(fow_rust.__file__).parent.glob("*.so")]))'],text=True))
    locked=[archive,sf,*map(Path,modules),*sorted(Path(__file__).parent.glob('*.py')),*sorted(Path(__file__).parent.glob('*.rs'))]
    locked.extend(p for p in source.rglob('*') if p.is_file() and not any(x in p.parts for x in ('target','__pycache__')) and '.egg-info' not in str(p))
    manifest=dict(python=str(python),stockfish=str(sf),source=str(source),upstreamCommit='5ba2c31e52868ba79e34e3eb2e042e14847ab4a9',
        expectedFilesSha256={str(p.relative_to(ROOT)):sha(p) for p in locked},
        rustVersion=subprocess.check_output([str(old/'cargo/bin/rustc'),'--version'],env=env,text=True).strip())
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest),flush=True)


if __name__=='__main__':main()
