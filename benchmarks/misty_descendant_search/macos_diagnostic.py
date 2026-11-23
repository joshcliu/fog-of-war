"""Separate Mac fixed-work diagnostic; never resumes a Linux cohort or plays games."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from benchmarks.misty_bridge.install import extract_regular, sha
from benchmarks.misty_system_allocator.build import patch


def save(path, value):
    path.write_text(json.dumps(value, indent=2)+'\n')


def tree_rss(pid):
    rows = [line.split() for line in subprocess.check_output(
        ['ps', '-axo', 'pid=,ppid=,rss='], text=True).splitlines()]
    entries = [(int(p), int(parent), int(rss)*1024) for p,parent,rss in rows]
    owned = {pid}
    while True:
        added = {p for p,parent,_ in entries if parent in owned}
        if added <= owned:
            break
        owned |= added
    return sum(rss for p,_,rss in entries if p in owned)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status']=='registered' and not plan['strengthEvidence']
    assert platform.system()=='Darwin' and platform.machine()=='arm64'
    out, build = ROOT/plan['output'], ROOT/plan['build']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting for local compute slot', attempts=[], games=0,
                    linuxPreflightPassed=False, strengthEvidence=False)

    def checkpoint(**kwargs):
        progress.update(kwargs, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', progress)

    def provenance():
        for name, digest in plan['expectedFilesSha256'].items():
            assert sha(ROOT/name)==digest, name

    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            provenance()
            build.mkdir(parents=True, exist_ok=False)
            save(out/'protocol.json', plan)
            save(out/'host.json', dict(system=platform.system(),machine=platform.machine(),
                platform=platform.platform(),processorCount=os.cpu_count()))
            deadline = time.monotonic()+plan['wallSeconds']
            env = dict(os.environ, CARGO_BUILD_JOBS='2', CARGO_NET_OFFLINE='true',
                RUSTUP_TOOLCHAIN='stable', RAYON_NUM_THREADS='4', OPENBLAS_NUM_THREADS='1',
                UV_CACHE_DIR=str(build/'uv-cache'), UV_PYTHON_DOWNLOADS='never')

            def run(label, command, timeout=300, cwd=ROOT):
                provenance()
                folder = out/label
                folder.mkdir(exist_ok=False)
                command = [str(x) for x in command]
                save(folder/'command.json', dict(command=command,nice=10,cwd=str(cwd)))
                attempt = dict(label=label,status='running')
                progress['attempts'].append(attempt)
                checkpoint(status=label, active=label)
                start = time.monotonic()
                stop = min(deadline, start+timeout)
                peak, error = 0, None
                with (folder/'stdout.txt').open('w') as stdout, (folder/'stderr.txt').open('w') as stderr:
                    child = subprocess.Popen(['nice','-n','10',*command], cwd=cwd,
                        env=env,stdout=stdout,stderr=stderr,start_new_session=True,pass_fds=(slot,))
                    try:
                        while child.poll() is None:
                            peak = max(peak,tree_rss(child.pid))
                            if peak>plan['resources']['aggregateRssGiB']*1024**3:
                                raise RuntimeError('Local aggregate RSS gate exceeded')
                            if time.monotonic()>=stop:
                                raise TimeoutError('Local diagnostic wall deadline')
                            time.sleep(.25)
                    except BaseException as exc:
                        error = repr(exc)
                        if child.poll() is None:
                            os.killpg(child.pid,signal.SIGTERM)
                            try: child.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                os.killpg(child.pid,signal.SIGKILL);child.wait()
                    rc = child.wait()
                execution = dict(returncode=rc,elapsedSeconds=time.monotonic()-start,
                                 peakProcessTreeRssBytes=peak,error=error)
                save(folder/'execution.json',execution)
                attempt.update(status='completed' if rc==0 and error is None else 'failed',**execution)
                checkpoint(active=None)
                assert rc==0 and error is None, f'Preserved failed local step: {label}'
                return folder

            source = build/'source'
            source.mkdir()
            extract_regular(ROOT/plan['archive'],source)
            patch(source)
            linux = json.loads((ROOT/plan['linuxManifest']).read_text())
            prefix = '.build/misty-system-allocator-v1/source/'
            expected = {name[len(prefix):]:digest for name,digest in linux['expectedFilesSha256'].items()
                        if name.startswith(prefix)}
            assert expected, 'Missing Linux source identity'
            for name,digest in expected.items():
                assert sha(source/name)==digest, f'Reconstructed source differs: {name}'
            save(out/'source-parity.json',dict(passed=True,files=len(expected),
                expectedFilesSha256=expected,nativeSourceChanged=False))
            runtime = run('toolchain',[shutil.which('rustc'),'--version','--verbose'],30)
            sf_archive = build/'stockfish.tar'
            run('stockfish-download',['curl','--fail','--silent','--show-error','--location',
                '--max-time','180',plan['stockfish']['url'],'-o',sf_archive],190)
            assert sha(sf_archive)==plan['stockfish']['sha256']
            sfdir = build/'stockfish';sfdir.mkdir();extract_regular(sf_archive,sfdir)
            matches = list(sfdir.rglob('stockfish-macos-m1-apple-silicon'))
            assert len(matches)==1 and matches[0].is_file()
            sf = matches[0];sf.chmod(0o755)
            venv = build/'venv';python = venv/'bin/python';uv = shutil.which('uv')
            assert uv
            run('venv',[uv,'venv','--python',sys.executable,venv],60)
            run('dependencies',[uv,'pip','install','--python',python,'-r',source/'requirements.lock',
                '-e',source,'maturin==1.15.0'],300)
            env['VIRTUAL_ENV'] = str(venv)
            env['PATH'] = str(venv/'bin')+os.pathsep+env['PATH']
            run('native-build',[venv/'bin/maturin','develop','--release','--locked'],
                1200,cwd=source/'fow_rust')
            identity = run('runtime-identity',[python,'-c',
                'import json,platform,pathlib,numpy,chess,fow_rust; '
                'print(json.dumps(dict(python=platform.python_version(),numpy=numpy.__version__,'
                'chess=chess.__version__,allocator=fow_rust.research_allocator(),'
                'modules=[str(p) for p in pathlib.Path(fow_rust.__file__).parent.glob("*.so")])) )'],30)
            meta = json.loads((identity/'stdout.txt').read_text())
            assert meta['allocator']=='system' and meta['numpy']=='2.4.6' and meta['chess']=='1.11.2'
            assert meta['modules']
            save(out/'runtime-manifest.json',dict(**meta,pythonPath=str(python),stockfish=str(sf),
                sourceParityFiles=len(expected),stockfishSha256=sha(sf),
                nativeModuleHashes={name:sha(Path(name)) for name in meta['modules']},
                rustVersion=(runtime/'stdout.txt').read_text().strip(),platform='macOS arm64',
                linuxInterchangeable=False))
            entry = run('entrypoint-checks',[python,ROOT/'benchmarks/misty_descendant_search/checks.py'],30)
            assert 'Ran 6 tests' in (entry/'stderr.txt').read_text()
            groups = []
            for i, seed in enumerate(plan['solverSeeds']):
                rows = {}
                arms = ['parent','off','on']
                if i%2: arms.reverse()
                for arm in arms:
                    folder = run(f'solver-{seed}-{arm}',[python,
                        ROOT/'benchmarks/misty_descendant_search/probe.py','--mode','solver',
                        '--arm',arm,'--case',ROOT/plan['case'],'--seed',seed,'--stockfish',sf],90)
                    row = json.loads((folder/'stdout.txt').read_text().strip().splitlines()[-1])
                    assert row['passed'] and row['mode']=='solver' and row['arm']==arm
                    rows[arm] = row
                assert rows['parent']['before']==rows['off']['before']==rows['on']['before']
                assert rows['parent']['fingerprint']==rows['off']['fingerprint']
                assert rows['parent']['fingerprint']['roots']==rows['on']['fingerprint']['roots']
                groups.append(dict(seed=seed,matchedInputs=True,defaultOffParity=True,
                    parent=rows['parent']['fingerprint']['observed'],candidate=rows['on']['fingerprint']['observed']))
                checkpoint(groups=groups)
            assert any(g['candidate']['maxExpandedDepth']>=4 for g in groups), 'No demonstrated deeper expansion'
            provenance()
            save(out/'gate.json',dict(passed=True,platform='macOS arm64',groups=groups,
                protocolSha256=sha(args.plan),strengthEvidence=False,linuxPreflightPassed=False,
                gamesAuthorized=False))
            checkpoint(status='complete; Mac mechanism evidence only; Linux validation remains required',active=None)
    except BaseException as error:
        checkpoint(status='stopped; preserve and review',error=repr(error),active=None)
        raise


if __name__=='__main__':main()
