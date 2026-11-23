"""Isolated Linux installation from the pinned source archive, under caller's lock."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(url, path):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'fow-misty-study'}),timeout=180) as src:
        with path.open('xb') as dst:
            shutil.copyfileobj(src,dst)


def extract_regular(archive, destination):
    """Source/release archives need only directories and regular files."""
    with tarfile.open(archive) as tar:
        for member in tar:
            target = destination/member.name
            if not target.resolve().is_relative_to(destination.resolve()):
                raise ValueError('Unsafe archive path')
            if member.isdir():
                target.mkdir(parents=True,exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True,exist_ok=True)
                with tar.extractfile(member) as src, target.open('xb') as dst:
                    shutil.copyfileobj(src,dst)
                target.chmod(member.mode & 0o777)
            else:
                raise ValueError('Unsupported archive member: '+member.name)


def main():
    out = Path(sys.argv[1]).absolute(); out.mkdir(parents=True,exist_ok=False)
    archive = ROOT/'benchmarks/misty_bridge/upstream-5ba2c31.tar.gz'
    source = out/'source'; source.mkdir(); extract_regular(archive,source)
    env = dict(os.environ, CARGO_HOME=str(out/'cargo'), RUSTUP_HOME=str(out/'rustup'),
               CARGO_BUILD_JOBS='2',RAYON_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1')
    # Isolated toolchain; no shell profile, system install, or existing env edits.
    installer = out/'rustup-init.sh'
    download('https://sh.rustup.rs',installer)
    subprocess.run(['sh',str(installer),'-y','--profile','minimal','--default-toolchain','1.87.0',
                    '--no-modify-path'],env=env,check=True)
    env['PATH'] = str(out/'cargo/bin')+os.pathsep+env['PATH']
    uv = shutil.which('uv')
    if not uv:
        raise RuntimeError('Expected existing repository uv runtime')
    venv = out/'venv'; python = venv/'bin/python'
    subprocess.run([uv,'venv','--python',sys.executable,str(venv)],env=env,check=True)
    subprocess.run([uv,'pip','install','--python',str(python),'-r',str(source/'requirements.lock'),
                    '-e',str(source),'maturin==1.15.0'],env=env,check=True)
    env['VIRTUAL_ENV'] = str(venv); env['PATH'] = str(venv/'bin')+os.pathsep+env['PATH']
    subprocess.run([str(venv/'bin/maturin'),'develop','--release','--locked'],
                   cwd=source/'fow_rust',env=env,check=True)
    # Same official evaluator major release as the upstream deployment.
    sf_archive = out/'stockfish-sf18-avx2.tar'
    download('https://github.com/official-stockfish/Stockfish/releases/download/sf_18/stockfish-ubuntu-x86-64-avx2.tar',sf_archive)
    sf_dir=out/'stockfish-release'; sf_dir.mkdir(); extract_regular(sf_archive,sf_dir)
    matches=list(sf_dir.rglob('stockfish-ubuntu-x86-64-avx2'))
    if len(matches)!=1 or not matches[0].is_file():
        raise ValueError('Unexpected Stockfish release layout')
    stockfish=matches[0]; stockfish.chmod(0o755)
    probe=subprocess.check_output([str(stockfish)],input='uci\nquit\n',text=True,timeout=30)
    if 'Stockfish 18' not in probe:
        raise ValueError('Stockfish release identity failed')
    (out/'stockfish-uci.txt').write_text(probe)
    modules=json.loads(subprocess.check_output([str(python),'-c',
        'import fow_rust,json; from pathlib import Path; p=Path(fow_rust.__file__).parent; '
        'print(json.dumps([str(f) for f in p.glob("*.so")]))'],text=True))
    if not modules:raise ValueError('Native extension not found')
    locked=[archive,installer,sf_archive,stockfish,*map(Path,modules)]
    locked.extend(p for p in source.rglob('*') if p.is_file() and
                  not any(s in p.parts for s in ('target','__pycache__')) and '.egg-info' not in str(p))
    manifest=dict(python=str(python),stockfish=str(stockfish),source=str(source),
        upstreamCommit='5ba2c31e52868ba79e34e3eb2e042e14847ab4a9',profile='v1.6',
        rustVersion=subprocess.check_output([str(out/'cargo/bin/rustc'),'--version'],env=env,text=True).strip(),
        pythonVersion=subprocess.check_output([str(python),'--version'],text=True).strip(),
        packages=subprocess.check_output([uv,'pip','freeze','--python',str(python)],text=True),
        expectedFilesSha256={str(p.relative_to(ROOT)):sha(p) for p in locked})
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:v for k,v in manifest.items() if k!='expectedFilesSha256'}),flush=True)


if __name__=='__main__':main()
