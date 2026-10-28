"""Build Linux equivalents, validate them, and run the registered server depth study.

Run only through remote_worker.py --managed-lock. The setup and preflight own the
compute slot; the existing depth runner reacquires it for each balanced pair.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results/sketch5-2026-10-25'
sys.path.insert(0, str(ROOT / 'benchmarks'))
from compute_slot import compute_slot


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, indent=2) + '\n')


def run(cmd, **kwargs):
    print('Running ' + repr([str(x) for x in cmd]), flush=True)
    subprocess.run([str(x) for x in cmd], cwd=ROOT, check=True, **kwargs)


def main():
    if os.uname().nodename != 'sketch5.csail.mit.edu':
        raise SystemExit('This setup must run on Sketch5, never on the laptop.')
    OUT.mkdir(parents=True, exist_ok=True)
    progress = OUT / 'setup.json'
    save(progress, {'status': 'setting up', 'host': os.uname().nodename,
                    'startedAt': datetime.now(timezone.utc).isoformat()})
    try:
        with compute_slot('Sketch5 environment, Linux builds and validation'):
            # Private runtime and packages; no global installations or AFS credentials.
            run(['python3', '-m', 'pip', 'install', '--target', ROOT / '.tools', 'uv==0.9.5'])
            uv = ROOT / '.tools/bin/uv'
            env = dict(os.environ, UV_PYTHON_INSTALL_DIR=str(ROOT / '.tools/python'),
                       UV_CACHE_DIR=str(ROOT / '.cache/uv'))
            if not (ROOT / '.venv/bin/python').exists():
                run([uv, 'venv', '--python', '3.14.0', ROOT / '.venv'], env=env)
            python = ROOT / '.venv/bin/python'
            run([uv, 'pip', 'install', '--python', python, '-r', 'requirements.txt',
                 '-r', 'requirements-research.txt'], env=env)
            # Harness expects a Git revision. This is an explicit transfer snapshot,
            # with the original commit and every dirty file hash in its manifest.
            if not (ROOT / '.git').exists():
                run(['git', 'init', '-b', 'sketch5-transfer'])
                run(['git', 'add', 'agent', 'research', 'reference', 'native', 'benchmarks',
                     'scripts', 'tests', 'vendor', 'viewer', 'docs', 'Makefile',
                     'README.md', 'AI_USAGE.md', '.gitignore', 'requirements.txt', 'requirements-research.txt',
                     'run.sh', 'run_reference.sh', 'run_research.sh'])
                run(['git', '-c', 'user.name=Fog research snapshot', '-c',
                     'user.email=local-snapshot@localhost', 'commit', '-m',
                     'Local transfer snapshot; origin and dirty source hashes in transfer-manifest.json'])
            run([python, 'scripts/setup_stockfish.py', '--jobs', '2'])
            run([python, 'scripts/build_native.py'])
            env = dict(os.environ, PYTHONPATH='vendor/mit-starter')
            run([python, '-m', 'unittest', 'discover', '-s', 'vendor/mit-starter', '-p', 'test_*.py', '-v'], env=env)
            env['PYTHONPATH'] = 'agent:vendor/mit-starter'
            run([python, '-m', 'unittest', 'discover', '-s', 'tests', '-v'], env=env)
            old_plan = json.loads((ROOT / 'benchmarks/plans/adaptive-depth-2026-10-22.json').read_text())
            sources = [('incumbent', 'results/arena-openings-v1'),
                       ('candidate', 'results/adaptive-depth-2026-10-22/candidate')]
            build_records = {}
            for name, source in sources:
                source = ROOT / source
                target = OUT / name
                if not target.exists():
                    shutil.copytree(source, target)
                for file in source.rglob('*'):
                    rel = str(file.relative_to(ROOT))
                    if file.suffix in ('.cpp', '.hpp', '.py'):
                        assert sha(file) == old_plan['expectedFilesSha256'][rel], rel
                        assert sha(target / file.relative_to(source)) == sha(file), rel
                assets = target / 'reference/assets'
                assets.mkdir(parents=True, exist_ok=True)
                for filename in ['stockfish14', 'Stockfish-COPYING.txt', 'manifest.json']:
                    shutil.copy2(ROOT / 'reference/assets' / filename, assets / filename)
                run(['g++', '-std=c++17', '-O3', '-DNDEBUG', '-pthread', target / 'native/obscuro.cpp', '-o', assets / 'obscuro'])
                run(['g++', '-std=c++17', '-O3', '-DNDEBUG', '-fPIC', '-shared', target / 'native/belief.cpp', '-o', assets / 'libfogbelief.so'])
                record = {'sourceParent': str(source.relative_to(ROOT)),
                          'sourceFiles': {str(f.relative_to(target)): sha(f) for f in target.rglob('*') if f.suffix in ('.cpp', '.hpp', '.py')},
                          'artifacts': {f.name: sha(f) for f in assets.iterdir() if f.is_file()},
                          'compiler': subprocess.check_output(['g++', '--version'], text=True).splitlines()[0],
                          'platform': os.uname().sysname + ' ' + os.uname().machine}
                save(target / 'linux-build.json', record)
                build_records[name] = record
            preflight = OUT / 'preflight'
            preflight.mkdir(exist_ok=True)
            for name, source in [('native-tests', OUT / 'candidate/native/tests.cpp'),
                                 ('depth-policy-tests', ROOT / 'benchmarks/adaptive_depth/policy_tests.cpp')]:
                run(['g++', '-std=c++17', '-O2', '-pthread', '-I', OUT / 'candidate/native', source, '-o', preflight / name])
                run([preflight / name, OUT / 'candidate/reference/assets/stockfish14'])
            import run_clock_smoke as checks
            checks.DEST, checks.SNAPSHOT, checks.CHAMPION = preflight, OUT / 'candidate', OUT / 'incumbent'
            compatibility = checks.compare_fixed('g++')
            save(preflight / 'preflight.json', {'passed': True, 'fixedCompatibility': compatibility,
                 'binarySha256': sha(OUT / 'candidate/reference/assets/obscuro'),
                 'tests': ['official referee suite', 'project suite', 'native structural',
                           'depth thresholds/cache/real-engine/deadline recovery', '8 fixed-work decisions'],
                 'builds': build_records})
            # Lock hashes only after validated Linux artifacts exist, before games.
            protocol = json.loads((ROOT / 'benchmarks/plans/sketch5-depth-2026-10-25.json').read_text())
            plan = dict(protocol)
            plan['candidateRoot'] = str((OUT / 'candidate').relative_to(ROOT))
            plan['candidateBinarySha256'] = sha(OUT / 'candidate/reference/assets/obscuro')
            plan['preflight'] = str((preflight / 'preflight.json').relative_to(ROOT))
            locked = [f for name, _ in sources for f in (OUT / name).rglob('*') if f.is_file()]
            locked += [ROOT / p for p in ['benchmarks/reference_match.py', 'benchmarks/run_depth_eval.py',
                'benchmarks/run_server_depth_eval.py', 'scripts/setup_sketch5.py',
                'vendor/mit-starter/referee.py', 'vendor/mit-starter/baseline.py',
                'benchmarks/plans/sketch5-depth-2026-10-25.json']]
            plan['expectedFilesSha256'] = {str(f.relative_to(ROOT)): sha(f) for f in locked}
            plan['stages'] = []
            for stage_id, seeds, base, inc in [('safety', range(48001,48005),5,.05), ('screen',range(48101,48113),180,2)]:
                jobs = []
                for seed in seeds:
                    job = f'depth-{stage_id}-{seed}'
                    args = ['--candidate','research','--opponent','research',
                        '--candidate-root',str(OUT/'candidate'),'--baseline-root',str(OUT/'incumbent'),
                        '--pairs','1','--colors','both','--seed',str(seed),'--seconds','1',
                        '--worlds','256','--opponent-worlds','256','--capacity','1000000',
                        '--retained-worlds','4096','--base-time',str(base),'--increment',str(inc),
                        '--max-plies','1000','--candidate-arg=--eval-depth-policy','--candidate-arg=clock',
                        '--opponent-arg=--retained-worlds','--opponent-arg=4096']
                    jobs.append({'name':job,'output':str((OUT/job).relative_to(ROOT)),'args':args})
                plan['stages'].append({'id':stage_id,'expectedGames':len(jobs)*2,'incrementSeconds':inc,
                                      'gate':{'minimumPoints':15 if stage_id=='screen' else 0},'jobs':jobs})
            plan_path = OUT / 'locked-plan.json'
            if plan_path.exists():
                raise RuntimeError('Locked plan already exists; inspect it and resume the runner instead of rebuilding.')
            save(plan_path, plan)
            save(progress, {'status':'validation passed; starting separate Linux study',
                            'planSha256':sha(plan_path),'host':os.uname().nodename})
        run([python,'-u','benchmarks/run_server_depth_eval.py','--plan',plan_path])
    except BaseException as error:
        save(progress, {'status':'stopped; review required','error':repr(error)})
        raise


if __name__ == '__main__':
    main()
