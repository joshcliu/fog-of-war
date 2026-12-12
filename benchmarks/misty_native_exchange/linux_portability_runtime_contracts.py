"""Admission plus runtime-provenance contracts; no bot or native library runs."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]


def runtime_contracts(out):
    from benchmarks.misty_native_exchange import linux_portability as target
    from benchmarks import run_depth_eval
    fixture = out/'runtime-fixture'
    fixture.mkdir()
    artifact = fixture/'dependency.bin'
    artifact.write_bytes(b'frozen fixture bytes')
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    manifest = dict(python=sys.executable, expectedFilesSha256={'dependency.bin':digest})
    manifest_path = fixture/'runtime.json'
    manifest_path.write_text(json.dumps(manifest))
    plan = dict(manifest='runtime.json', build='isolated')
    modules = {}
    for name, path in (
            ('fow_bounded', 'source/src/fow_bounded.py'),
            ('fow_chess.engine_v2', 'source/src/fow_chess/engine_v2.py'),
            ('fow_chess.cfr.gt_cfr', 'source/src/fow_chess/cfr/gt_cfr.py'),
            ('fow_rust.fow_rust', 'native/fow_rust/fow_rust.so')):
        file = fixture/'isolated/parent'/path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text('metadata fixture only; never imported')
        modules[name] = SimpleNamespace(__file__=str(file))

    rejected = []
    with patch.object(target, 'ROOT', fixture), patch.object(run_depth_eval, 'ROOT', fixture), \
         patch.dict(sys.modules, modules):
        receipt = target.runtime_receipt(plan, loaded=True)
        assert len(receipt['loadedModules']) == 4
        assert receipt['pythonSha256'] == hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
        for kind in ('changed-dependency', 'missing-dependency', 'wrong-interpreter', 'foreign-module'):
            artifact.write_bytes(b'frozen fixture bytes')
            manifest_path.write_text(json.dumps(manifest))
            if kind == 'changed-dependency': artifact.write_bytes(b'changed fixture bytes')
            elif kind == 'missing-dependency': artifact.unlink()
            elif kind == 'wrong-interpreter':
                manifest_path.write_text(json.dumps(dict(manifest, python=str(fixture/'wrong-python'))))
            fake = SimpleNamespace(__file__=str(artifact)) if kind == 'foreign-module' else modules['fow_chess.engine_v2']
            with patch.dict(sys.modules, {'fow_chess.engine_v2':fake}):
                try:
                    target.runtime_receipt(plan, loaded=True)
                except (AssertionError, ValueError):
                    rejected.append(kind)
                else:
                    raise AssertionError('Accepted invalid runtime: '+kind)
    return dict(passed=True, validRuntimeAccepted=True, checks=1+len(rejected),
                rejected=rejected, realEngineImports=0, nativeCalls=0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--child-output', type=Path)
    args = parser.parse_args()
    from benchmarks.misty_reachability.local import locked_job, save
    if args.child_output:
        from benchmarks.misty_native_exchange.linux_portability_contracts import contracts
        admission = contracts(args.child_output)
        runtime = runtime_contracts(args.child_output)
        save(args.child_output/'result.json', dict(passed=admission['passed'] and runtime['passed'],
            admission=admission, runtime=runtime, checks=admission['checks']+runtime['checks'],
            engineProcesses=0, newGames=0, linuxValidated=False, strengthEvidence=False,
            limitations='Metadata admission and provenance only; no compiler, Linux execution, '
                        'native function, inherited-lock or match validation.'))
        return
    plan = json.loads(args.plan.read_text())
    with locked_job(args.plan) as job:
        folder = job.run('admission-runtime-contracts', [job.runtime['pythonPath'], __file__,
            '--plan', args.plan.resolve(), '--child-output', job.out/'admission-runtime-contracts'],
            plan['processSeconds'])
        save(job.out/'gate.json', json.loads((folder/'result.json').read_text()))


if __name__ == '__main__':
    main()
