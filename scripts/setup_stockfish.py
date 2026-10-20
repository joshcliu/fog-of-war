"""Build the paper's Stockfish 14 and pinned default NNUE, without global installs."""
from pathlib import Path
import argparse
import hashlib
import json
import platform
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[1]
COMMIT='773dff020968f7a6f590cfd53e8fd89f12e15e36'
REPOSITORY='https://github.com/official-stockfish/Stockfish.git'
NETWORK='nn-3475407dc199.nnue'
NETWORK_SHA256='3475407dc19973ea44467678634cce023d620e419770c111cc8937fe6689ec87'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,help='Reuse a verified sf_14 source checkout')
    parser.add_argument('--jobs',type=int,default=2)
    args=parser.parse_args()
    if args.jobs<1:
        parser.error('jobs must be positive')
    source=(args.source or ROOT/'.build/stockfish14').resolve()
    if not source.exists():
        source.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(['git','clone','--depth','1','--branch','sf_14',REPOSITORY,str(source)],check=True)
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()
    if head!=COMMIT:
        raise SystemExit(f'Unexpected Stockfish commit: {head}')
    original=subprocess.check_output(['git','show','HEAD:src/Makefile'],cwd=source).decode()
    patched=original.replace('-fexperimental-new-pass-manager','')
    # This removed flag only selects a pass manager now used by default in clang.
    makefile=source/'src/Makefile'
    if makefile.read_text() not in (original,patched):
        raise SystemExit('Unexpected local Makefile changes')
    changes=subprocess.check_output(['git','diff','HEAD','--name-only'],cwd=source,text=True).splitlines()
    if set(changes)-{'src/Makefile'}:
        raise SystemExit('Unexpected local engine-source changes')
    makefile.write_text(patched)
    network=source/'src'/NETWORK
    if not network.exists():
        subprocess.run(['curl','--fail','--location','--retry','2',
                        'https://tests.stockfishchess.org/api/nn/'+NETWORK,'--output',str(network)],check=True)
    if sha(network)!=NETWORK_SHA256:
        raise SystemExit('NNUE checksum mismatch; remove the corrupt network and retry')
    system,machine=platform.system(),platform.machine().lower()
    if machine in ('arm64','aarch64'):
        arch='apple-silicon' if system=='Darwin' else 'armv8'
    elif machine in ('x86_64','amd64'):
        arch='x86-64'
    else:
        raise SystemExit(f'Unsupported architecture: {machine}')
    compiler='clang' if system=='Darwin' else 'gcc'
    command=['make',f'-j{args.jobs}','build',f'ARCH={arch}',f'COMP={compiler}']
    subprocess.run(command,cwd=source/'src',check=True)
    assets=ROOT/'reference/assets'
    assets.mkdir(parents=True,exist_ok=True)
    shutil.copy2(source/'src/stockfish',assets/'stockfish14')
    shutil.copy2(source/'Copying.txt',assets/'Stockfish-COPYING.txt')
    manifest={'name':'Stockfish 14','repository':REPOSITORY,'commit':COMMIT,
              'sourceDirectory':str(source),'network':NETWORK,'networkSha256':NETWORK_SHA256,
              'engineSha256':sha(assets/'stockfish14'),'buildCommand':command,
              'platform':platform.platform(),'license':'GPL-3.0',
              'sourceModification':'Remove obsolete clang -fexperimental-new-pass-manager flag only'}
    (assets/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest,indent=2))


if __name__=='__main__':
    main()
