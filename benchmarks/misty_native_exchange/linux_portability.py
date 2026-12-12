"""Conditional Linux function-port validation; never launches a game.

The Mac screen and independent review must finish before this draft can be
registered. Reuse the frozen scalar/guard tests on an isolated copy of the Linux
release, with a freshly compiled shared library. Full controller/wire validation
is a later gate, not implied by these function tests.
"""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def admission(plan):
    """Require the complete external screen, not an optimistic partial score."""
    if plan['status'] != 'registered':
        raise ValueError('Draft portability protocol is not runnable')
    gate = read(ROOT/plan['macScreenGate'])
    review = read(ROOT/plan['macScreenReview'])
    score = gate['summary']
    assert gate['passed'] is True and review['passed'] is True
    assert review['targetGatePassed'] is True
    assert score['completedGames'] == score['expectedGames'] == 24
    assert score['partial'] is False and score['cleanAudits'] is True
    assert score['points'] >= 15 and score['technicalFailures'] == score['forfeits'] == 0
    assert all(review['scores'][key] == score[key]
               for key in ('completedGames', 'points', 'wins', 'draws', 'losses'))
    assert len(review['games']) == 24
    assert gate['protocolSha256'] == sha(ROOT/plan['macScreenProtocol'])
    for path in (plan['macScreenGate'], plan['macScreenReview']):
        assert path in plan['expectedFilesSha256'], 'Terminal evidence must be pinned before registration'
    for path in plan['prerequisites']:
        assert read(ROOT/path)['passed'] is True, path


def release_paths(plan):
    parent = ROOT/plan['build']/'parent'
    sys.path[:0] = [str(parent/'native'), str(parent/'source/src')]
    for relative, digest in plan['releaseSourceIdentity'].items():
        assert sha(parent/relative) == digest, relative
    return parent


def verify_runtime(plan):
    # Pinning the manifest alone does not verify the installation it describes.
    from benchmarks.run_depth_eval import verify_files
    manifest = read(ROOT/plan['manifest'])
    verify_files(manifest)
    assert Path(sys.executable).resolve() == Path(manifest['python']).resolve()
    return manifest


def runtime_receipt(plan, *, loaded=False):
    manifest = verify_runtime(plan)
    receipt = dict(manifest=plan['manifest'], manifestSha256=sha(ROOT/plan['manifest']),
                   python=sys.executable, pythonSha256=sha(sys.executable),
                   pythonVersion=sys.version, loadedModules={})
    if loaded:
        parent = ROOT/plan['build']/'parent'
        for name, directory in (
                ('fow_bounded', parent/'source/src'),
                ('fow_chess.engine_v2', parent/'source/src'),
                ('fow_chess.cfr.gt_cfr', parent/'source/src'),
                ('fow_rust.fow_rust', parent/'native')):
            module = sys.modules[name]
            path = Path(module.__file__).resolve()
            assert path.is_relative_to(directory.resolve()), (name, path)
            receipt['loadedModules'][name] = dict(path=str(path), sha256=sha(path))
    return receipt


def setup(plan, out):
    parent = release_paths(plan)
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(read(ROOT/plan['manifest'])['stockfish'], enabled=True)
    import fow_bounded as runtime
    import fow_rust.fow_rust as native_runtime
    from fow_chess import engine_v2
    from fow_chess.cfr import gt_cfr
    from fow_chess.engine_profile import PROFILES
    from benchmarks.misty_native_exchange.binding import Exchange
    assert Path(engine_v2.__file__).resolve().is_relative_to((parent/'source/src').resolve())
    assert Path(native_runtime.__file__).resolve().is_relative_to((parent/'native').resolve())
    PROFILES['v1.6'].apply_process_flags()
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1')
    receipt = read(out/'build.json')
    kernel = out/receipt['library']
    assert sha(kernel) == receipt['librarySha256']
    return runtime, engine_v2, gt_cfr, Exchange(kernel, runtime)


def build(plan, out):
    source = ROOT/'benchmarks/misty_native_exchange/exchange.cpp'
    kernel = out/'exchange.so'
    assert not kernel.exists()
    command = ['c++', '-O3', '-std=c++17', '-Wall', '-Wextra', '-Werror',
               '-fPIC', '-shared', str(source), '-o', str(kernel)]
    version = subprocess.run(['c++', '--version'], check=True, capture_output=True,
                             text=True, timeout=10).stdout
    subprocess.run(command, check=True, timeout=plan['buildSeconds'])
    assert kernel.read_bytes()[:4] == b'\x7fELF'
    return dict(passed=True, command=command, compiler=version,
                sourceSha256=sha(source), library=kernel.name,
                librarySha256=sha(kernel), platform=sys.platform)


def stage(plan, name, fd):
    # A child receives the parent's real lock descriptor. Direct unguarded
    # --stage execution is rejected, including a descriptor for another file.
    from benchmarks.compute_slot import LOCK
    a, b = os.fstat(fd), LOCK.stat()
    assert (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    from benchmarks.run_depth_eval import verify_files
    verify_files(plan)
    verify_runtime(plan)
    out = ROOT/plan['output']
    if name == 'build':
        result = build(plan, out)
        result['runtime'] = runtime_receipt(plan)
        return result
    release_paths(plan)
    if name in ('contracts', 'compare'):
        from benchmarks.misty_native_exchange import probe
        function = probe.contracts if name == 'contracts' else probe.compare_guards
        with patch.object(probe, 'setup', setup):
            result = function(plan, out)
        result['runtime'] = runtime_receipt(plan, loaded=True)
        return result
    if name == 'broad':
        from benchmarks.misty_native_exchange.broad import compare
        broad = read(ROOT/plan['broadProtocol'])
        receipt = read(out/'build.json')
        broad.update(manifest=plan['manifest'], seed=plan['broadSeed'],
            library=str((out/receipt['library']).relative_to(ROOT)),
            librarySha256=receipt['librarySha256'],
            prerequisites=[str((out/'contracts.json').relative_to(ROOT))])
        folder = out/'broad'
        result = compare(broad, folder)
        result['runtime'] = runtime_receipt(plan, loaded=True)
        return result
    raise ValueError(name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=('build', 'contracts', 'compare', 'broad'))
    parser.add_argument('--slot-fd', type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    assert sys.platform == 'linux', 'Linux portability study only'
    if plan['status'] != 'registered':
        raise ValueError('Draft portability protocol is not runnable')
    admission(plan)
    if args.stage:
        assert args.slot_fd is not None
        from benchmarks.sketch5_parallel import save
        result = stage(plan, args.stage, args.slot_fd)
        save(ROOT/plan['output']/(args.stage+'.json'), result)
        return

    from benchmarks.compute_slot import compute_slot
    from benchmarks.host_admission import HostAdmission
    from benchmarks.run_depth_eval import verify_files
    from benchmarks.sketch5_parallel import hardware_gate, run_logged, save
    from benchmarks.misty_catastrophe_shortcircuit.release import extract
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting for compute', attempts=[], strengthEvidence=False)

    def record(**values):
        state.update(values, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', state)

    record()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan)
            admission(plan)
            save(out/'protocol.json', plan)
            save(out/'hardware.json', hardware_gate())
            for name in plan['expectedFilesSha256']:
                if name.startswith('benchmarks/'):
                    target = out/'source-snapshot'/name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT/name, target)
            pins = extract(plan)
            save(out/'release-manifest.json', dict(hashes=pins, changedSourceFiles=[]))
            manifest = verify_runtime(plan)
            readiness = HostAdmission(plan['hostAdmission'], [126,127,254,255], out/'host-admission')
            deadline = time.monotonic()+plan['wallSeconds']
            results = {}
            generated = {}
            for name in ('build', 'contracts', 'compare', 'broad'):
                verify_files(plan)
                verify_runtime(plan)
                assert all(sha(ROOT/path) == digest for path, digest in pins.items())
                assert all(sha(ROOT/path) == digest for path, digest in generated.items())
                record(status='waiting for host readiness', active=None, pending=name)
                readiness.wait(name)
                remaining = deadline-time.monotonic()
                if remaining <= 0:
                    raise TimeoutError('Portability study wall budget exhausted')
                record(status='running', active=name, pending=None)
                attempt = dict(id=name, status='running')
                state['attempts'].append(attempt)
                record()
                command = [manifest['python'], ROOT/'benchmarks/misty_thp/launch.py',
                    '--mode', 'off', '--', manifest['python'], __file__, '--plan', args.plan.resolve(),
                    '--stage', name, '--slot-fd', fd]
                try:
                    result = run_logged(command, out/name, 0,
                        timeout=min(plan['processSeconds'], remaining), slot_fd=fd)
                except BaseException as exc:
                    attempt.update(status='failed', error=repr(exc))
                    record(active=None)
                    raise
                attempt.update(result, status='completed' if result['returncode'] == 0 else 'failed')
                record(active=None)
                assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 6*1024**3
                verify_files(plan)
                verify_runtime(plan)
                assert all(sha(ROOT/path) == digest for path, digest in pins.items())
                assert all(sha(ROOT/path) == digest for path, digest in generated.items())
                result_path = out/(name+'.json')
                results[name] = read(result_path)
                generated[str(result_path.relative_to(ROOT))] = sha(result_path)
                if name == 'build':
                    kernel = out/results[name]['library']
                    assert sha(kernel) == results[name]['librarySha256']
                    generated[str(kernel.relative_to(ROOT))] = sha(kernel)
                save(out/'generated-manifest.json', dict(hashes=generated))
                if not results[name]['passed']:
                    break
            passed = len(results) == 4 and all(v['passed'] for v in results.values())
            save(out/'gate.json', dict(passed=passed, completed=True, stages=results,
                generatedHashes=generated,
                newGames=0, strengthEvidence=False, defaultChanged=False,
                controllerValidated=False, automaticGameLaunch=False,
                next='Separate Linux full-controller parity and ordinary-history safety required' if passed
                     else 'Diagnostic rejected; preserve evidence, no rerolls or games'))
            record(status='completed', mechanismGatePassed=passed)
    except BaseException as exc:
        record(status='failed; preserve evidence', active=None, error=repr(exc))
        raise


if __name__ == '__main__':
    main()
