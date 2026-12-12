"""Opt-in final publication from search, retaining required king-risk checks."""
from copy import copy
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, sha, unpack

ARCHIVE = 'fogitos-anytime-native-policy-128-rc1.zip'
LABEL = 'Fogitos Anytime Native Policy 128 RC1'


def patch_source(source):
    runtime = source / 'src/fow_bounded.py'
    code = runtime.read_text()
    assert 'ENABLE_NATIVE_POLICY_COMMIT' not in code
    code = replace(code,
        "kind=('king_checked_policy' if getattr(turn, 'priming_decision', False) else 'full_commit'),",
        "kind=('king_checked_policy' if (ENABLE_NATIVE_POLICY_COMMIT or getattr(turn, 'priming_decision', False)) else 'full_commit'),")
    code += '\n\n# Research-only: required checks still precede every published policy.\nENABLE_NATIVE_POLICY_COMMIT = False\n'
    compile(code, str(runtime), 'exec')
    runtime.write_text(code)
    engine = source / 'src/fow_chess/engine_v2.py'
    code = replace(engine.read_text(),
        "and getattr(_bounded.CURRENT, 'priming_decision', False)):",
        "and (_bounded.ENABLE_NATIVE_POLICY_COMMIT or getattr(_bounded.CURRENT, 'priming_decision', False))):")
    code = replace(code, "_bounded.commit_stage('king_checked_policy', move)",
        "_bounded.commit_stage('native_policy_commit' if _bounded.ENABLE_NATIVE_POLICY_COMMIT else 'king_checked_policy', move)")
    compile(code, str(engine), 'exec')
    engine.write_text(code)


def build(parent, source, out):
    archive = out / ARCHIVE
    with ZipFile(parent) as src, ZipFile(archive, 'x') as dst:
        manifest = index(src)
        engine = 'correctness/source/src/fow_chess/engine_v2.py'
        changes = {f'correctness/source/{n}': (source/n).read_bytes()
                   for n in ('src/fow_bounded.py', 'src/fow_chess/engine_v2.py')}
        shortcut = 'benchmarks/misty_catastrophe_shortcircuit/patch.py'
        changes[shortcut] = replace(src.read(shortcut).decode(),
            hashlib.sha256(src.read(engine)).hexdigest(),
            hashlib.sha256(changes[engine]).hexdigest()).encode()
        policy = 'benchmarks/misty_catastrophe_shortcircuit/policy.py'
        changes[policy] = replace(src.read(policy).decode(),
            '        fow_bounded.ENABLE_QUICK_STANDBY = True',
            '        fow_bounded.ENABLE_QUICK_STANDBY = True\n        fow_bounded.ENABLE_NATIVE_POLICY_COMMIT = True').encode()
        adapter = 'benchmarks/misty_deadline_contract/adapter.py'
        changes[adapter] = replace(src.read(adapter).decode(),
            "        row['wideRefinement']",
            "        row['nativePolicyCommit'] = dict(enabled=runtime.ENABLE_NATIVE_POLICY_COMMIT)\n        row['wideRefinement']").encode()
        changes['launch.py'] = replace(src.read('launch.py').decode(), manifest['candidate'], LABEL).encode()
        for name, blob in changes.items():
            compile(blob, name, 'exec')
            manifest['files'][name] = dict(bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest())
        manifest.update(candidate=LABEL, baseArchiveSha256=sha(parent),
                        nativePolicyCommit=True, experimental=True, arenaValidated=False)
        changes['package-manifest.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
        for entry in src.infolist():
            dst.writestr(copy(entry), changes[entry.filename] if entry.filename in changes else src.read(entry))
    with ZipFile(parent) as base, ZipFile(archive) as new:
        assert base.namelist() == new.namelist()
        assert {n for n in base.namelist() if base.read(n) != new.read(n)} == set(changes)
        for name in new.namelist():
            if name.endswith('.so') or name.endswith('/stockfish'):
                assert new.read(name) == base.read(name)
    unpack(archive, out/'candidate-package', sha(archive))
    return dict(archive=str(archive.relative_to(ROOT)), sha256=sha(archive), label=LABEL,
                nativeAndEvaluatorUnchanged=True, changedFiles=sorted(changes))
