"""Exact Linux filter-order qualification; self-locked, no game dispatch."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.misty_catastrophe_shortcircuit.release import extract
from benchmarks.misty_observation_order import build


def read(path):
    return json.loads(Path(path).read_text())


def controller_gate(plan, pairs):
    eligible = [r for r in pairs if r['eligible']]
    assert all(math.isfinite(r['workRateRatio']) and r['workRateRatio'] > 0 for r in eligible)
    speed = math.exp(statistics.mean(math.log(r['workRateRatio']) for r in eligible)) if eligible else None
    availability = all(not (r['offWorlds'] > 0 and r['onWorlds'] == 0) for r in pairs)
    return dict(timedPairs=pairs, eligiblePairs=len(eligible), geometricWorkRateSpeedup=speed,
        noAvailabilityRegression=availability, passed=len(eligible) >= plan['minimumEligiblePairs']
        and speed >= plan['minimumWorkRateSpeedup'] and availability)


def child(args, plan):
    """Only invoked by the locked parent; independently verify actual imports."""
    try:
        import fow_rust.fow_rust as native
        import fow_chess.engine_v2 as engine
        import fow_chess.cfr.gt_cfr as solver
        import fow_bounded as runtime
        identity = {str(Path(m.__file__).resolve().relative_to(ROOT)): sha(m.__file__)
            for m in (native, engine, solver, runtime)}
        route = ROOT/plan['build']/('parent' if args.mode == 'parent' else 'candidate')
        assert Path(native.__file__).resolve().is_relative_to(route/'native')
        assert all(Path(m.__file__).resolve().is_relative_to(route/'source/src')
            for m in (engine, solver, runtime))
        for path, digest in identity.items(): assert plan['hashes'][path] == digest, path
        save(args.output/'identity.json', identity)
        if args.stage in ('parity', 'exact', 'timing'):
            from benchmarks.misty_observation_order import checks_v2 as checks
            result = (checks.baseline_fingerprint(plan['paritySeed']) if args.stage == 'parity'
                else checks.exact(plan) if args.stage == 'exact' else checks.timing(plan))
        else:
            from benchmarks.misty_observation_order.controller import probe
            result = probe(plan, args.stage, args.index, args.mode, args.repeat, args.output)
        assert result['passed']; save(args.output/'result.json', result)
    except BaseException as error:
        save(args.output/'failure.json', dict(passed=False, error=repr(error))); raise


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=('parity', 'exact', 'timing', 'fixed', 'timed'))
    p.add_argument('--index', type=int); p.add_argument('--mode')
    p.add_argument('--repeat', type=int, default=0); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = read(a.plan)
    if a.stage: child(a, plan); return
    assert sys.platform == 'linux' and plan['status'] == 'registered'
    assert not plan['automaticGameLaunch'] and not plan['defaultChanged']
    assert read(ROOT/plan['priorNativeReview'])['gatePassed']
    assert read(ROOT/plan['priorControllerReview'])['gatePassed']
    state = read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert state['status'] == 'completed' and state['exitCode'] == 0
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
        save(out/'protocol.json', plan); progress = dict(attempts=[], partial=True); generated = {}
        end = time.monotonic()+plan['wallSeconds']
        def record(**kwargs):
            progress.update(kwargs, checkedAt=datetime.now(timezone.utc).isoformat()); save(out/'progress.json', progress)
        def verify():
            expected = {**plan['hashes'], **generated}
            actual = {name: sha(ROOT/name) for name in expected}
            assert expected == actual, 'Source or generated artifact changed'
            return dict(hashes=actual, checkedAt=datetime.now(timezone.utc).isoformat())
        try:
            save(out/'verified-inputs-before.json', verify()); save(out/'hardware.json', hardware_gate())
            for name in plan['hashes']:
                if name.startswith('benchmarks/') and name.endswith('.py'):
                    dest = out/'source-snapshot'/name; dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT/name, dest)
            generated.update(extract(plan))
            target = ROOT/plan['build']/'candidate'
            source = ROOT/plan['build']/'parent/source'
            assert sha(source/'fow_rust/src/lib.rs') == plan['nativeSourceSha256']
            save(out/'patch.json', build.prepare(dict(source=str(source.relative_to(ROOT)), build=str(target.relative_to(ROOT)))))
            generated.update({str(f.relative_to(ROOT)): sha(f) for f in (target/'source').rglob('*') if f.is_file()})
            # Preserve the actual generated edits for a passive local audit.
            # Linux binaries remain on Sketch5; their full pre/post hash receipts
            # are checked separately and never described as a local rehash.
            source_evidence = {}
            for name in read(out/'patch.json')['changed']:
                original = target/'source'/name
                archived = out/'generated-source'/name
                archived.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, archived)
                source_evidence[str(original.relative_to(ROOT))] = str(archived.relative_to(ROOT))
                generated[str(archived.relative_to(ROOT))] = sha(archived)
            python = Path(read(ROOT/plan['manifest'])['python'])
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            def admit(label):
                verify(); record(status='waiting for host readiness', pending=label, active=None)
                admission.wait(label); assert time.monotonic() < end
            def run(label, command, seconds):
                verify(); remaining = end-time.monotonic(); assert remaining > 0
                attempt = dict(label=label, status='running'); progress['attempts'].append(attempt)
                record(status='running', active=label, pending=None)
                try:
                    result = run_logged(command, out/label, 0, timeout=min(seconds, remaining), slot_fd=fd)
                    attempt.update(**result, status='completed' if result['returncode'] == 0 else 'failed')
                except BaseException as error: attempt.update(status='failed', error=repr(error)); raise
                finally: record(active=None)
                verify(); assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 6*1024**3, label
            toolchain = ROOT/'.build/misty-5ba2c31-v1'
            env = ['env', f'CARGO_HOME={toolchain}/cargo', f'RUSTUP_HOME={toolchain}/rustup',
                'CARGO_BUILD_JOBS=2', 'RAYON_NUM_THREADS=4', 'OPENBLAS_NUM_THREADS=1', 'MALLOC_ARENA_MAX=2',
                f'CARGO_TARGET_DIR={target}/target', f'PATH={toolchain}/cargo/bin:{python.parent}:'+os.environ['PATH']]
            admit('build')
            run('build', [*env, python.parent/'maturin', 'build', '--release', '--locked', '--offline',
                '--manifest-path', target/'source/fow_rust/Cargo.toml', '--interpreter', python,
                '--out', target/'wheels'], plan['buildSeconds'])
            build.unpack(target)
            generated.update({str(f.relative_to(ROOT)): sha(f) for f in (target/'native').rglob('*') if f.is_file()})
            child_plan = dict(plan, hashes={**plan['hashes'], **generated})
            child_path = out/'child-protocol.json'; save(child_path, child_plan)
            generated[str(child_path.relative_to(ROOT))] = sha(child_path)
            save(out/'candidate-manifest.json', dict(hashes=generated, sourceEvidence=source_evidence,
                changedFiles=read(out/'patch.json')['changed'], defaultChanged=False))
            def stage(label, kind, mode='on', index=None, repeat=0):
                parent = mode == 'parent'
                native = ROOT/plan['build']/'parent/native' if parent else target/'native'
                src = source if parent else target/'source'
                paths = os.pathsep.join(map(str, [native, src/'src', ROOT, ROOT/'vendor/mit-starter']))
                args = [python, ROOT/'benchmarks/misty_thp/launch.py', '--mode', 'off', '--', python,
                    Path(__file__), '--plan', child_path, '--stage', kind, '--mode', mode,
                    '--repeat', repeat, '--output', out/label]
                if index is not None: args.extend(['--index', index])
                run(label, ['env', f'PYTHONPATH={paths}', 'RAYON_NUM_THREADS=4', 'OPENBLAS_NUM_THREADS=1',
                    'MALLOC_ARENA_MAX=2', *args], plan['childSeconds'])
                result = read(out/label/'result.json'); assert result['passed']; return result
            admit('native-correctness-and-throughput')
            original = stage('parent-parity', 'parity', 'parent')
            off = stage('candidate-default-off-parity', 'parity', 'off')
            assert original == off
            exact = stage('exact-and-oracle', 'exact')
            native = stage('fixed-work-throughput', 'timing')
            save(out/'native-gate.json', dict(passed=native['useful'], exact=exact, timing=native,
                defaultOffParity=True, newGames=0, strengthEvidence=False))
            if not native['useful']:
                save(out/'gate.json', dict(passed=False, nativeGatePassed=False, controllerExecuted=False,
                    completed=True, integrityPassed=True, newGames=0, defaultChanged=False))
                save(out/'verified-inputs-after.json', verify())
                record(status='completed; native usefulness gate failed', partial=False); return
            admit('fixed-controller-and-deadlines')
            for i in range(len(plan['fixedCases'])):
                rows = {m: stage(f'fixed-{i}-0-{m}', 'fixed', m, i) for m in ('parent', 'off', 'on')}
                assert rows['parent']['before'] == rows['off']['before'] == rows['on']['before']
                assert rows['parent']['fingerprint'] == rows['off']['fingerprint'] == rows['on']['fingerprint']
            for i in (0, 1):
                one = stage(f'fixed-{i}-0-one', 'fixed', 'one', i)
                cancel = stage(f'fixed-{i}-0-checkpoint-cancel', 'fixed', 'checkpoint-cancel', i)
                stage(f'fixed-{i}-0-root-cancel', 'fixed', 'root-cancel', i)
                for key in ('move', 'roots', 'iterations', 'treeNodes', 'policy', 'actionValues', 'rng', 'snapshot', 'risk'):
                    assert one['fingerprint'][key] == cancel['fingerprint'][key], key
            pairs = []
            for i in range(len(plan['timedCases'])):
                for repeat in range(plan['timedRepeats']):
                    admit(f'timed-pair-{i}-{repeat}')
                    order = ('off', 'on') if (i+repeat) % 2 == 0 else ('on', 'off')
                    rows = {m: stage(f'timed-{i}-{repeat}-{m}', 'timed', m, i, repeat) for m in order}
                    off, on = rows['off'], rows['on']; assert off['before'] == on['before']
                    eligible = min(off['workUnits'], on['workUnits']) >= plan['minimumTimedWork']
                    ratio = (on['workUnits']/on['beliefSeconds'])/(off['workUnits']/off['beliefSeconds']) if eligible else None
                    pairs.append(dict(index=i, repeat=repeat, eligible=eligible, workRateRatio=ratio,
                        offWork=off['workUnits'], onWork=on['workUnits'], offBeliefSeconds=off['beliefSeconds'],
                        onBeliefSeconds=on['beliefSeconds'], offEmergency=off['emergency'], onEmergency=on['emergency'],
                        offWorlds=off['currentWorlds'], onWorlds=on['currentWorlds']))
            result = controller_gate(plan, pairs)
            save(out/'gate.json', dict(**result, nativeGatePassed=True, controllerExecuted=True,
                completed=True, integrityPassed=True, fixedWorkControllerExact=True,
                cancellationPairs=2, newGames=0, strengthEvidence=False, defaultChanged=False,
                next='Independent terminal audit; a pass only permits separately registered Linux wire safety.'))
            save(out/'verified-inputs-after.json', verify())
            record(status='completed; qualification only', partial=False)
        except BaseException as error:
            record(status='failed; preserve evidence', active=None, error=repr(error)); raise


if __name__ == '__main__': main()
