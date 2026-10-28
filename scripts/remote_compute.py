"""Upload source, launch detached compute, and fetch results using an existing SSH login.

Fails closed when the authenticated control socket is unavailable. Never asks for
credentials, retries authentication, or falls back to laptop compute.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / '.remote-compute.json'
SOURCE_DIRS = ('agent', 'research', 'reference', 'native', 'benchmarks', 'scripts',
               'tests', 'vendor', 'viewer', 'docs')
TEXT_SUFFIXES = {'.py', '.cpp', '.hpp', '.h', '.c', '.rs', '.json', '.jsonl', '.md',
                 '.txt', '.model', '.pgn', '.csv', '.html', '.css', '.js', '.toml',
               '.yaml', '.yml', '.log', '.patch', '.stdout', '.stderr', '.gz', '.sh'}

# Read-only client-side status implementation. This can inspect an older worker
# while its source lock is held; no deployment or credentials are needed.
STATUS_READER = '''import json,os,pathlib,sys
from datetime import datetime,timezone
rows=[]
for path in sorted((pathlib.Path(sys.argv[1])/'results/remote-jobs').glob('*/state.json')):
 row=json.loads(path.read_text()); live=False
 if row.get('pid'):
  try:
   proc=pathlib.Path('/proc')/str(row['pid'])
   if proc.stat().st_uid==os.getuid():
    command=(proc/'cmdline').read_bytes()
    live=b'remote_worker.py' in command and row['id'].encode() in command
  except (FileNotFoundError,ProcessLookupError): pass
  except PermissionError: live=None
 row['processPresent']=live
 if row['status'] in ('queued','running') and live is False:
  row['status']='interrupted; inspect logs before resuming'
 if row['status'] in ('queued','running') and live is None:
  row['status']='unverified; process metadata inaccessible'
 rows.append(row)
print(json.dumps({'host':os.uname().nodename,'checkedAt':datetime.now(timezone.utc).isoformat(),'jobs':rows},indent=2))
'''


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def selected_files():
    for directory in (*SOURCE_DIRS, 'results'):
        for p in sorted((ROOT / directory).rglob('*')):
            parts = p.relative_to(ROOT).parts
            if p.is_symlink() or not p.is_file():
                continue
            if any(x in {'.git', '.venv', '__pycache__', '.secrets', '.cache', 'remote-jobs'}
                   or x.startswith('.env') or 'token' in x.lower() for x in parts):
                continue
            if directory == 'results' and any(x.startswith('sketch5-') for x in parts):
                continue  # Server-owned output is never pushed back over newer data.
            if 'assets' in parts and p.suffix != '.model':
                continue  # Linux binaries and their build manifests belong to the server.
            if str(p.relative_to(ROOT)) == 'results/remote-status.json':
                continue
            if p.suffix not in TEXT_SUFFIXES and p.name not in ('Makefile', 'LICENSE', 'COPYING'):
                continue
            yield p
    for name in ('Makefile', 'README.md', 'AI_USAGE.md', 'AGENTS.md', '.gitignore',
                 'requirements.txt', 'requirements-research.txt', 'run.sh', 'run_reference.sh', 'run_research.sh'):
        p = ROOT / name
        if p.is_file():
            yield p


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['upload', 'status', 'fetch', 'run', 'logs'])
    p.add_argument('--id')
    p.add_argument('--managed-lock', action='store_true')
    p.add_argument('--gpu-pilot', action='store_true', help='Bounded, explicitly authorized attacker GPU profile')
    args, command = p.parse_known_args()
    if command and command[0] == '--':
        command = command[1:]
    config = json.loads(CONFIG.read_text())
    if not Path(config['controlSocket']).exists():
        raise SystemExit('Authenticated SSH session unavailable. Reconnect in Terminal with: '
                         + shlex.join(['ssh','-F',config['sshConfig'],config['host']])
                         + '. Existing detached jobs do not depend on this connection.')
    ssh = ['ssh', '-F', config['sshConfig'], '-S', config['controlSocket'],
           '-o', 'BatchMode=yes', '-o', 'ProxyCommand=false']
    subprocess.run([*ssh, '-O', 'check', config['host']], check=True, timeout=10)
    def remote(argv, **kwargs):
        try:
            return subprocess.run([*ssh, config['host'], shlex.join(argv)], check=True, **kwargs)
        except subprocess.CalledProcessError as error:
            # Captured status errors used to be hidden behind a generic SSH
            # exit code, incorrectly suggesting that authentication had failed.
            # These commands carry no credentials; expose their diagnostic only.
            if error.stderr:
                print(error.stderr, file=sys.stderr)
            raise
    remote_root = config['root']
    if args.action == 'upload':
        files = list(selected_files())
        manifest = {'createdAt': datetime.now(timezone.utc).isoformat(),
                    'originCommit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                    'originDirty': True, 'files': {str(f.relative_to(ROOT)): sha(f) for f in files}}
        # tar contains allowlisted regular files only, with relative paths.
        with tempfile.TemporaryFile() as archive:
            with tarfile.open(fileobj=archive, mode='w:gz') as tar:
                for f in files:
                    tar.add(f, arcname=str(f.relative_to(ROOT)), recursive=False)
                content = json.dumps(manifest, indent=2).encode()
                info = tarfile.TarInfo('transfer-manifest.json'); info.size = len(content)
                tar.addfile(info, io.BytesIO(content))
            size = archive.tell(); archive.seek(0)
            code = """import fcntl,hashlib,json,pathlib,sys,tarfile
root=pathlib.Path(sys.argv[1]); (root/'results').mkdir(exist_ok=True)
with (root/'results/.source-slot.lock').open('a+') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 with tarfile.open(fileobj=sys.stdin.buffer,mode='r|gz') as tar:
  for member in tar:
   target=root/member.name
   if not member.isfile() or not target.resolve().is_relative_to(root.resolve()): raise ValueError('Unsafe archive member')
   target.parent.mkdir(parents=True,exist_ok=True)
   target.write_bytes(tar.extractfile(member).read())
 manifest=json.loads((root/'transfer-manifest.json').read_text())
 for name,digest in manifest['files'].items():
  assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest,name
 print(json.dumps({'verifiedFiles':len(manifest['files']),'originCommit':manifest['originCommit']}))
"""
            remote(['python3', '-c', code, remote_root], stdin=archive)
        print(json.dumps({'uploadedBytes': size, 'sourceFiles': len(files)}))
    elif args.action == 'fetch':
        # Incremental, one-way, no deletions; preserve every historical local run.
        inventory = remote(['python3','-c',
            'import json,pathlib,sys; r=pathlib.Path(sys.argv[1]); print(json.dumps([str(p.relative_to(r)) for p in sorted((r/"results").glob("sketch5-*")) if p.is_dir() and not p.is_symlink()]))',
            remote_root],capture_output=True,text=True)
        paths=json.loads(inventory.stdout)
        for relative in [*paths,'results/remote-jobs']:
            if Path(relative).is_absolute() or '..' in Path(relative).parts or not relative.startswith('results/'):
                raise ValueError('Unexpected remote results path')
            destination = ROOT / relative
            destination.mkdir(parents=True, exist_ok=True)
            subprocess.run(['rsync', '-rt', '--exclude=reference/assets/', '--exclude=*-probe',
                '--exclude=*-tests', '-e', shlex.join(ssh),
                f"{config['host']}:{remote_root}/{relative}/", str(destination) + '/'], check=True)
        result = remote(['python3', '-c', STATUS_READER, remote_root], capture_output=True, text=True)
        (ROOT / 'results/remote-status.json').write_text(result.stdout)
        print(result.stdout)
    elif args.action == 'status':
        result = remote(['python3', '-c', STATUS_READER, remote_root], capture_output=True, text=True)
        (ROOT / 'results/remote-status.json').write_text(result.stdout)
        print(result.stdout)
    elif args.action == 'logs':
        if not args.id or not all(c.isalnum() or c in '-_' for c in args.id):
            p.error('--id is required')
        remote(['tail', '-n', '45', remote_root + '/results/remote-jobs/' + args.id + '/run.log'])
    else:
        if not args.id or not command:
            p.error('run requires --id UNIQUE_ID -- COMMAND...')
        command = ['env', f'PATH={remote_root}/.tools/bin:{remote_root}/.venv/bin:/usr/local/bin:/usr/bin:/bin',
                   f'UV_PYTHON_INSTALL_DIR={remote_root}/.tools/python', *command]
        remote(['python3', remote_root + '/scripts/remote_worker.py', 'launch', args.id,
                *(['--managed-lock'] if args.managed_lock else []),
                *(['--gpu-pilot'] if args.gpu_pilot else []), '--', *command])


if __name__ == '__main__':
    main()
