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
               'tests', 'vendor', 'viewer', 'docs', 'submission')
TEXT_SUFFIXES = {'.py', '.cpp', '.hpp', '.h', '.c', '.rs', '.json', '.jsonl', '.md',
                 '.txt', '.model', '.pgn', '.csv', '.html', '.css', '.js', '.toml',
               '.yaml', '.yml', '.log', '.patch', '.stdout', '.stderr', '.gz', '.sh', '.inc'}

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
 # A compact read-only progress view for the verified live worker. This does
 # not fetch or overwrite canonical results, and is not evidence of completion.
 if live is True:
  try:
   root=pathlib.Path(sys.argv[1]).resolve(); command=row.get('command',[])
   plan_path=(root/command[command.index('--plan')+1]).resolve()
   if plan_path.is_relative_to(root) and plan_path.stat().st_size<524288:
    plan=json.loads(plan_path.read_text()); progress_path=(root/plan['output']/'progress.json').resolve()
    if progress_path.is_relative_to(root/'results') and progress_path.stat().st_size<524288:
     progress=json.loads(progress_path.read_text())
     compact={k:progress[k] for k in ('status','checkedAt','active','activeGame','pendingGame','error',
      'admissionSecondsCharged','availabilitySuspensions','inheritedGames','newlyCompletedGames') if k in progress}
     compact['completedGroups']={k:len(progress[k]) for k in ('parity','capacity','deadlines','private','pairs') if isinstance(progress.get(k),list)}
     if isinstance(progress.get('stages'),dict):
      fields=('games','expectedGames','points','wins','draws','losses','failures','partial','cleanAudits','emergencyDecisions','candidateEmergencyDecisions')
      compact['stages']={name:{k:value[k] for k in fields if k in value} for name,value in progress['stages'].items() if isinstance(value,dict)}
     startup_path=progress_path.parent/'startup-preflight.json'
     if startup_path.is_file() and startup_path.stat().st_size<262144:
      startup=json.loads(startup_path.read_text()).get('trials',[])
      compact['startupTrials']=[{k:t[k] for k in ('seed','color','ready','seconds','error') if k in t} for t in startup]
     compact['source']='live progress snapshot; not a completed result'
     row['studyProgress']=compact
  except (OSError,ValueError,KeyError,IndexError,TypeError):pass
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


def planned_files(plans):
    """Upload pinned inputs only; active local result streams are not sources."""
    available = {str(p.relative_to(ROOT)): p for p in selected_files()}
    wanted = {'scripts/remote_compute.py', 'scripts/remote_worker.py'}
    for path in plans:
        path = path.resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError('Upload plan must be inside the repository')
        wanted.add(str(path.relative_to(ROOT)))
        plan = json.loads(path.read_text())
        pins = plan.get('hashes', plan.get('expectedFilesSha256'))
        if not isinstance(pins, dict) or not pins:
            raise ValueError('Upload plan must declare nonempty source/input hashes')
        for name, expected in pins.items():
            relative = Path(name)
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError('Invalid pinned path: '+name)
            if relative.parts[0] == 'results' and any(x.startswith('sketch5-') for x in relative.parts):
                continue  # Server-owned evidence is verified by the study, never uploaded.
            # Public replay collections are opt-in pinned study inputs, never
            # part of a blanket source upload. No arbitrary data or secrets.
            if (len(relative.parts) in (3, 4) and relative.parts[0] == 'data'
                    and relative.parts[1].startswith('public-top20-')
                    and relative.suffix == '.json'
                    and ((len(relative.parts) == 3 and relative.name in
                          {'plan.json', 'manifest.json', 'leaderboard.json', 'selection.json'})
                         or (len(relative.parts) == 4 and relative.parts[2] == 'replays'))):
                candidate = ROOT / relative
                if (candidate.is_file() and not any(p.is_symlink() for p in
                        [candidate, *candidate.parents]) and candidate.resolve().is_relative_to(ROOT)):
                    available[name] = candidate
            if name not in available:
                # Binary inputs are opt-in and must also match the protocol digest.
                feature_cache = (len(relative.parts) == 3 and relative.parts[0] == 'results'
                        and relative.suffix == '.npz'
                        and (relative.parts[1].startswith('local-root-marginal-foundation-')
                             or (relative.parts[1] == 'local-private-search-apprentice-data-2026-11-16-v1'
                                 and relative.name in {'train.npz', 'test.npz', 'validation.npz', 'public.npz'})))
                frozen_player = (
                    name == 'results/local-on-policy-search-distillation-2026-11-16-v1/mixed.pt'
                    and expected == 'b6412ba9a61490a2986b4ddd7751194e737e57e85581c6d978c96856ecc68b39'
                ) or (
                    name == 'results/local-population-rollout-policies-2026-11-16-v1/pooled.pt'
                    and expected == 'c8078d1706440eb4d19dc1c8d8d4168ca88f0c93ecdcf1cb83961a0e729aae80'
                ) or (
                    name == 'results/local-raw-root-scorer-2026-11-13-v1/raw-2101132001.npz'
                    and expected == '3c72b8d9e7ded74346b0979d65231d39f7c4bebf417ad3a724b74ea26cb00119'
                ) or (
                    name == 'dist/fogitos-deadline-reserve-rc1.zip'
                    and expected == 'a105fa03ba34c20e0fd9fa4b7e10ed48fdc1fcd636730af2133b5fa4f1267dd8'
                )
                quality_replays = name in {
                    'data/quality-games-2026-11-23/local-v4plus.jsonl.gz',
                    'data/quality-games-2026-11-23/arena-top30-v4plus.jsonl.gz',
                }
                if feature_cache or frozen_player or quality_replays:
                    candidate = ROOT / relative
                    if (candidate.is_file() and not any(p.is_symlink() for p in
                            [candidate, *candidate.parents]) and candidate.resolve().is_relative_to(ROOT)):
                        available[name] = candidate
            if name not in available:
                raise ValueError('Pinned input excluded by upload policy: '+name)
            if sha(available[name]) != expected:
                raise ValueError('Pinned input changed: '+name)
            wanted.add(name)
    return [available[name] for name in sorted(wanted)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['upload', 'status', 'fetch', 'game-inventory', 'game-inventory-supplement', 'fetch-game-records', 'snapshot-games', 'runtime-metadata', 'run', 'logs', 'resources', 'storage', 'stop-after-game', 'cancel-queued'])
    p.add_argument('--runtime-manifest', type=Path, help='Frozen installation manifest for read-only dependency inventory')
    p.add_argument('--upload-plan', type=Path, action='append', default=[],
                   help='Upload only pinned inputs of these protocols; repeat for multiple studies')
    p.add_argument('--fetch-study', help='Fetch only this existing sketch5-* results directory and its matching job record')
    p.add_argument('--game-roster', type=Path, help='Closed replay path list for fetch-game-records')
    p.add_argument('--id')
    p.add_argument('--minimum-games', type=int, help='User-authorized stop-after-game boundary')
    p.add_argument('--limit', type=int, default=4, help='Maximum closed games for snapshot-games (1-8)')
    p.add_argument('--snapshot-stage', choices=('smoke','safety','screen','confirmation'), default='screen',
                   help='Closed-game stage to inspect; used only with snapshot-games')
    p.add_argument('--snapshot-integrity', action='store_true',
                   help='Outcome-blind closed window with raw telemetry for an integrity audit')
    p.add_argument('--resource-sample-seconds', type=int, default=0,
                   help='Optional read-only CPU/pressure sample for resources (0-20 seconds)')
    p.add_argument('--resource-all-lanes', action='store_true',
                   help='Read counters for all four previously calibrated CPU lanes; does not change affinity')
    p.add_argument('--resource-all-cpus', action='store_true',
                   help='Read all CPU idle counters and public core topology; never changes affinity')
    p.add_argument('--managed-lock', action='store_true')
    p.add_argument('--gpu-pilot', action='store_true', help='Bounded, explicitly authorized attacker GPU profile')
    args, command = p.parse_known_args()
    if (args.action == 'fetch-game-records') != (args.game_roster is not None):
        p.error('fetch-game-records requires --game-roster')
    if args.upload_plan and args.action != 'upload':
        p.error('--upload-plan only applies to upload')
    if args.fetch_study is not None and (args.action != 'fetch' or
            not args.fetch_study.startswith('sketch5-') or
            any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in args.fetch_study)):
        p.error('--fetch-study requires fetch and a single sketch5-* directory name')
    if (args.action == 'runtime-metadata') != (args.runtime_manifest is not None):
        p.error('runtime-metadata requires --runtime-manifest; no other action accepts it')
    if args.minimum_games is not None and args.action != 'stop-after-game':
        p.error('--minimum-games only applies to stop-after-game')
    if not 0 <= args.resource_sample_seconds <= 20 or (args.resource_sample_seconds and args.action != 'resources'):
        p.error('--resource-sample-seconds requires resources and a value from 0 to 20')
    if args.resource_all_lanes and (args.action != 'resources' or not args.resource_sample_seconds):
        p.error('--resource-all-lanes requires resources with a positive sample interval')
    if args.resource_all_cpus and (args.action != 'resources' or not args.resource_sample_seconds or args.resource_all_lanes):
        p.error('--resource-all-cpus requires resources with a positive interval, without --resource-all-lanes')
    if args.snapshot_stage != 'screen' and args.action != 'snapshot-games':
        p.error('--snapshot-stage is only valid with snapshot-games')
    if args.snapshot_integrity and args.action != 'snapshot-games':
        p.error('--snapshot-integrity is only valid with snapshot-games')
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
    if args.action in ('game-inventory', 'game-inventory-supplement'):
        # The census runs read-only and streams a compressed index to the caller.
        with Path(__file__).with_name('sketch5_game_inventory.py').open('rb') as source:
            mode = ['supplement'] if args.action.endswith('-supplement') else []
            remote(['python3', '-', remote_root + '/results', *mode], stdin=source, stdout=sys.stdout.buffer)
    elif args.action == 'fetch-game-records':
        reader = Path(__file__).with_name('sketch5_replay_bundle.py').read_text()
        with args.game_roster.open('rb') as roster:
            remote(['python3', '-c', reader, remote_root + '/results'], stdin=roster, stdout=sys.stdout.buffer)
    elif args.action == 'cancel-queued':
        if not args.id or not args.id.startswith('sketch5-') or not all(c.isalnum() or c in '-_' for c in args.id):
            p.error('cancel-queued requires a Sketch5 job ID')
        remote(['python3', '-c', Path(__file__).with_name('cancel_queued_remote.py').read_text(),
                remote_root, args.id])
    elif args.action == 'stop-after-game':
        if not args.id or args.minimum_games is None or args.minimum_games < 1:
            p.error('stop-after-game requires --id and --minimum-games')
        controller = ('drain_v7_overnight.py' if args.id == 'sketch5-v7-overnight-field-2026-11-24-v2'
                      else 'stop_confirmation_boundary.py')
        code = Path(__file__).with_name(controller).read_text()
        remote(['python3', '-c', code, remote_root, args.id, str(args.minimum_games)], timeout=3610)
    elif args.action == 'storage':
        # Match output, the checkout and the worker's temporary directory can be on different mounts.
        code = """import json, os, pathlib, sys, tempfile
paths = [pathlib.Path(sys.argv[1]) / 'results', pathlib.Path.home(), pathlib.Path(tempfile.gettempdir()), pathlib.Path('/dev/shm')]
for path in paths:
    if path.is_dir():
        usage = os.statvfs(path)
        print(json.dumps(dict(path=str(path), device=path.stat().st_dev, availableBytes=usage.f_bavail*usage.f_frsize, availableInodes=usage.f_favail)))
"""
        remote(['python3', '-c', code, remote_root])
    elif args.action == 'resources':
        # Read-only inventory; expose only this account's process identities.
        code = '''import json,os,pathlib,subprocess,time,sys
from datetime import datetime,timezone
owned=[];uid=os.getuid();proc=pathlib.Path('/proc')
for p in proc.iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=uid:continue
  s=dict(x.split(':',1) for x in (p/'status').read_text().splitlines() if ':' in x)
  owned.append(dict(pid=int(p.name),name=s['Name'].strip(),threads=int(s['Threads']),affinity=s['Cpus_allowed_list'].strip(),rss=s.get('VmRSS','0').strip()))
 except (FileNotFoundError,ProcessLookupError,PermissionError):pass
def query(args):
 try:
  r=subprocess.run(args,text=True,capture_output=True,timeout=10)
  return dict(returncode=r.returncode,stdout=r.stdout.strip(),stderr=r.stderr.strip())
 except (OSError,subprocess.TimeoutExpired) as e:return dict(error=str(e))
gpu=query(['nvidia-smi','--query-gpu=index,name,utilization.gpu,memory.used,memory.total','--format=csv,noheader'])
apps=query(['nvidia-smi','--query-compute-apps=pid,gpu_uuid,used_memory','--format=csv,noheader'])
ids={p['pid'] for p in owned};ours=[]
for line in apps.get('stdout','').splitlines():
 try:
  if int(line.split(',')[0]) in ids:ours.append(line)
 except ValueError:pass
sample=None;seconds=int(sys.argv[1]);lanes=[[126,127,254,255],[124,125,252,253],[122,123,250,251],[120,121,248,249]]
cpus=list(range(os.cpu_count())) if sys.argv[2]=='cpus' else [cpu for lane in lanes for cpu in lane] if sys.argv[2]=='all' else lanes[0]
if seconds:
 def counters():
  rows={}
  for line in (proc/'stat').read_text().splitlines():
   fields=line.split()
   if fields and fields[0].startswith('cpu') and fields[0][3:].isdigit() and int(fields[0][3:]) in cpus:
    values=[int(x) for x in fields[1:9]]
    if len(values)!=8 or min(values)<0:raise ValueError('Malformed CPU counters')
    rows[int(fields[0][3:])]=[sum(values),values[3]]
  if set(rows)!=set(cpus):raise ValueError('Missing allocated CPU counters')
  return rows
 before=counters();started=time.monotonic();time.sleep(seconds);after=counters();idle={}
 for cpu in cpus:
  total=after[cpu][0]-before[cpu][0];available=after[cpu][1]-before[cpu][1]
  if total<=0 or not 0<=available<=total:raise ValueError('Invalid CPU counter delta')
  idle[cpu]=available/total
 topology={}
 if sys.argv[2]=='cpus':
  for cpu in cpus:
   directory=pathlib.Path('/sys/devices/system/cpu')/('cpu'+str(cpu))
   topology[cpu]=dict(siblings=(directory/'topology/thread_siblings_list').read_text().strip(),
    nodes=sorted(p.name for p in directory.glob('node[0-9]*')))
 sample=dict(elapsedSeconds=time.monotonic()-started,before=before,after=after,idleByCpu=idle,
  measuredLanes=lanes if sys.argv[2] in ('all','cpus') else lanes[:1],measuredCpus=cpus,topology=topology,
  cpuPressure=(proc/'pressure/cpu').read_text(),memoryPressure=(proc/'pressure/memory').read_text(),
  note='Read-only availability snapshot; not a registered admission pass')
print(json.dumps(dict(checkedAt=datetime.now(timezone.utc).isoformat(),host=os.uname().nodename,logicalCPUs=os.cpu_count(),loadAverage=os.getloadavg(),ownedProcesses=owned,gpus=gpu,ownedGpuComputeProcesses=ours,gpuProcessQueryError=apps.get('stderr') or apps.get('error'),resourceSample=sample),indent=2))
'''
        remote(['python3', '-c', code, str(args.resource_sample_seconds),
                'cpus' if args.resource_all_cpus else 'all' if args.resource_all_lanes else 'primary'])
    elif args.action == 'runtime-metadata':
        path = (ROOT / args.runtime_manifest).resolve()
        if not path.is_relative_to(ROOT / 'results') or path.name != 'installation-manifest.json':
            p.error('Expected a frozen results installation manifest')
        from runtime_metadata_snapshot import REMOTE_READER
        result = remote(['python3', '-c', REMOTE_READER, remote_root,
                         str(path.relative_to(ROOT)), sha(path)], capture_output=True, text=True)
        print(result.stdout)
    elif args.action == 'snapshot-games':
        if not args.id or not all(c.isalnum() or c in '-_' for c in args.id) or not 1 <= args.limit <= 8:
            p.error('snapshot-games requires --id and --limit from1to8')
        from completed_game_snapshot import REMOTE_READER, save_snapshot
        result = remote(['python3', '-c', REMOTE_READER, remote_root, args.id, str(args.limit), args.snapshot_stage,
                         'integrity' if args.snapshot_integrity else 'diagnostic'],
                        capture_output=True, text=True)
        payload = json.loads(result.stdout)
        destination = save_snapshot(ROOT, payload)
        print(json.dumps(dict(snapshot=str(destination), selectedGames=payload['selectedGames'],
            completedSuccessfulGamesObserved=payload['completedSuccessfulGamesObserved'],
            bytes=payload['totalBytes'], strengthEvidence=False), indent=2))
    elif args.action == 'upload':
        files = planned_files(args.upload_plan) if args.upload_plan else list(selected_files())
        manifest = {'createdAt': datetime.now(timezone.utc).isoformat(),
                    'originCommit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                    'originDirty': True, 'files': {}}
        # tar contains allowlisted regular files only, with relative paths.
        with tempfile.TemporaryFile() as archive:
            with tarfile.open(fileobj=archive, mode='w:gz') as tar:
                for f in files:
                    name = str(f.relative_to(ROOT))
                    content = f.read_bytes()
                    info = tar.gettarinfo(str(f), arcname=name)
                    info.size = len(content)
                    tar.addfile(info, io.BytesIO(content))
                    manifest['files'][name] = hashlib.sha256(content).hexdigest()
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
   content=tar.extractfile(member).read()
   if member.name.startswith('data/public-top20-') and target.exists() and target.read_bytes()!=content:
    raise ValueError('Refusing to overwrite immutable public replay input: '+member.name)
   if target.suffix in ('.pt', '.zip') and target.exists() and target.read_bytes()!=content:
    raise ValueError('Refusing to overwrite frozen artifact: '+member.name)
   target.parent.mkdir(parents=True,exist_ok=True)
   target.write_bytes(content)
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
        job_path='results/remote-jobs'
        if args.fetch_study:
            selected='results/'+args.fetch_study
            if selected not in paths:
                p.error('Requested study is absent from remote results inventory')
            paths=[selected]
            job_path+='/' + args.fetch_study
        for relative in [*paths,job_path]:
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
