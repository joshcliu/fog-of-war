"""Read-only static audit of provisional-v1 packaging inputs; no bot execution.

This does not validate native loading, installed dependencies, memory, or gVisor.
It can run locally while the unchanged remote strength study owns compute.
"""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    assert not args.report.exists()
    plan_path = ROOT / 'results/submission-v1/package-plan.json'
    plan = json.loads(plan_path.read_text())
    identity_path = ROOT / plan['frozenIdentity']
    assert sha(identity_path.read_bytes()) == plan['frozenIdentitySha256']
    identity = json.loads(identity_path.read_text())
    assert plan['flags'] == identity['flags']
    locked = {**identity['candidateFiles'], **identity['manifest']['expectedFilesSha256']}
    destinations, present, remote = {}, {}, []
    for name, asset in plan['assets'].items():
        dest = PurePosixPath(asset['destination'])
        assert not dest.is_absolute() and '..' not in dest.parts
        assert str(dest) not in destinations
        assert asset['sha256'] == locked[name], name
        destinations[str(dest)] = name
        source = ROOT / name
        if source.is_file():
            assert not source.is_symlink() and sha(source.read_bytes()) == asset['sha256']
            present[name] = asset['sha256']
        else:
            remote.append(name)
    # Walk explicit imports of repository modules without importing any code.
    seen, edges = set(), []
    todo = ['benchmarks/misty_resolve_throughout/adapter.py']
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        assert name in destinations, 'Missing repository import: '+name
        tree = ast.parse((ROOT / name).read_text())
        modules = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.extend(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.append(node.module)
                modules.extend(node.module+'.'+a.name for a in node.names)
        for module in modules:
            if module.startswith('benchmarks.'):
                path = module.replace('.', '/')+'.py'
                if (ROOT / path).is_file():
                    todo.append(path)
                    edges.append([name, path])
    # Reconstruct the generated runtime's one textual scan-hook patch in memory.
    # No build script, engine module, native library, or test is executed.
    runtime = (ROOT / 'benchmarks/misty_deadline_contract/runtime.py').read_text()
    anchor = '        attr = getattr(self.engine, name)'
    assert runtime.count(anchor) == 1
    runtime = runtime.replace(anchor,
        '        attr = getattr(self.engine, "set_kluss_keep_from_coalesced" if ENABLE_COALESCED_KLUSS and name == "set_kluss_keep_from" else name)')
    runtime += '\n# Opt-in exact knowledge-distance scan optimization.\nENABLE_COALESCED_KLUSS = False\n'
    runtime_name = destinations['src/fow_bounded.py']
    assert sha(runtime.encode()) == plan['assets'][runtime_name]['sha256']
    ast.parse(runtime)
    archive = ROOT / 'benchmarks/misty_bridge/upstream-5ba2c31.tar.gz'
    assert sha(archive.read_bytes()) == '648761e3d8b7ca0186c1ce42545b53d16d6ec738b44ca40d8f2e09651dd4c0f7'
    with tarfile.open(archive) as bundle:
        requirements = bundle.extractfile('requirements.lock').read().decode()
    assert 'numpy==2.4.6' in requirements and 'chess==1.11.2' in requirements
    report = dict(passed=True, scope='Static packaging-input audit only',
        createdAt=datetime.now(timezone.utc).isoformat(), auditorSha256=sha(Path(__file__).read_bytes()),
        packagePlanSha256=sha(plan_path.read_bytes()), frozenIdentitySha256=sha(identity_path.read_bytes()),
        assetCount=len(destinations), locallyRehashed=present, remoteOnlyAssets=remote,
        repositoryImportClosure=sorted(seen), importEdges=sorted(edges),
        generatedRuntimeSha256=sha(runtime.encode()), generatedRuntimeMatchesFrozen=True,
        dependencyPins=dict(chess='1.11.2', numpy='2.4.6'), installedVersionsVerified=False,
        unresolved=['Remote installed dependency inventory and native ABI/CPU/shared-library inspection.',
                    'Relocatable launcher, native package layout and exact-runtime loading.',
                    'Dependency and corresponding-source closure, licenses, final ZIP limits.',
                    'Whole-process-tree/cgroup memory and RAM-backed writes under arena limits.',
                    'Offline startup, private wire and pause/resume tests; gVisor THP compatibility.'],
        nativeExecuted=False, botChanged=False, packageBuilt=False, uploadReady=False)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x') as handle:
        json.dump(report, handle, indent=2)
        handle.write('\n')
    print(json.dumps({k:report[k] for k in ('passed','scope','assetCount','generatedRuntimeMatchesFrozen','uploadReady')}))


if __name__ == '__main__':
    main()
