"""Publish completed solver passes before starting cancellable tree expansion.

Applied only to disposable frozen-package copies. Preserve the existing first /
every-32-pass checkpoint cadence, evaluator, search order and finite clock.
"""
from copy import copy
import hashlib
import json
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, sha, unpack


def patch_source(source):
    runtime = source / 'src/fow_bounded.py'
    code = runtime.read_text()
    assert 'ENABLE_PRE_EXPANSION_CHECKPOINT' not in code
    code += '\n\n# Experimental: publish complete passes before cancellable expansion.\nENABLE_PRE_EXPANSION_CHECKPOINT = False\n'
    compile(code, str(runtime), 'exec')
    runtime.write_text(code)
    solver = source / 'src/fow_chess/cfr/gt_cfr.py'
    before, native = solver.read_text().split('def solve_multiroot_rust_tree(', 1)
    anchor = '        if _bounded.expansion_budget_available(expansions_done, expansion_budget) and _bounded.expansion_allowed(eng):'
    native = replace(native, anchor, '''        if _bounded.ENABLE_PRE_EXPANSION_CHECKPOINT:
            # This pass is complete even if the next leaf evaluation expires.
            # Never label partially evaluated children as completed search.
            iters_completed += 1
            if _bounded.active() and (iters_completed == 1 or iters_completed % 32 == 0):
                _bounded.checkpoint(_bounded_readout())

''' + anchor)
    native = replace(native, '''        iters_completed += 1
        if _bounded.active():
            if iters_completed == 1 or iters_completed % 32 == 0:
                _bounded.checkpoint(_bounded_readout())''', '''        if not _bounded.ENABLE_PRE_EXPANSION_CHECKPOINT:
            iters_completed += 1
        if _bounded.active():
            if (not _bounded.ENABLE_PRE_EXPANSION_CHECKPOINT
                    and (iters_completed == 1 or iters_completed % 32 == 0)):
                _bounded.checkpoint(_bounded_readout())''')
    code = before + 'def solve_multiroot_rust_tree(' + native
    compile(code, str(solver), 'exec')
    solver.write_text(code)


def build(parent, source, out, label, filename):
    archive = out / filename
    with ZipFile(parent) as src, ZipFile(archive, 'x') as dst:
        manifest = index(src)
        changes = {f'correctness/source/{n}': (source/n).read_bytes()
                   for n in ('src/fow_bounded.py', 'src/fow_chess/cfr/gt_cfr.py')}
        name = 'benchmarks/misty_catastrophe_shortcircuit/policy.py'
        changes[name] = replace(src.read(name).decode(),
            '        fow_bounded.ENABLE_QUICK_STANDBY = True',
            '        fow_bounded.ENABLE_QUICK_STANDBY = True\n        fow_bounded.ENABLE_PRE_EXPANSION_CHECKPOINT = True').encode()
        name = 'benchmarks/misty_deadline_contract/adapter.py'
        changes[name] = replace(src.read(name).decode(), "        row['wideRefinement']",
            "        row['preExpansionCheckpoint'] = dict(enabled=runtime.ENABLE_PRE_EXPANSION_CHECKPOINT)\n        row['wideRefinement']").encode()
        changes['launch.py'] = replace(src.read('launch.py').decode(), manifest['candidate'], label).encode()
        for name, blob in changes.items():
            compile(blob, name, 'exec')
            manifest['files'][name] = dict(bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest())
        manifest.update(candidate=label, baseArchiveSha256=sha(parent),
                        preExpansionCheckpoint=True, experimental=True, arenaValidated=False)
        changes['package-manifest.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
        for entry in src.infolist():
            dst.writestr(copy(entry), changes.get(entry.filename, src.read(entry)))
    with ZipFile(parent) as old, ZipFile(archive) as new:
        assert old.namelist() == new.namelist()
        assert {n for n in old.namelist() if old.read(n) != new.read(n)} == set(changes)
        for name in new.namelist():
            if name.endswith('.so') or name.endswith('/stockfish'):
                assert old.read(name) == new.read(name)
    unpack(archive, out/'package', sha(archive))
    return dict(archive=str(archive.relative_to(ROOT)), sha256=sha(archive), label=label,
                nativeAndEvaluatorUnchanged=True, changedFiles=sorted(changes))
