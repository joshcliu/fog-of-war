"""Bound uncovered-world baseline evaluation as well as root initialization."""
from copy import copy
import hashlib
import json
from zipfile import ZipFile
from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT,sha,unpack

LABEL='Fogitos Memory Growth 128 RC3'
PARENT_LABEL='Fogitos Bounded Initialization 128 RC2'
ARCHIVE='fogitos-memory-growth-128-rc3.zip'
PARENT_ARCHIVE='fogitos-bounded-initialization-128-rc2.zip'

RUNTIME='''

ENABLE_BOOTSTRAP_BLUEPRINT = False

def bootstrap_material_value(board, perspective):
    from fow_chess.cfr.leaf_eval_stockfish import (
        king_aware_leaf_enabled, king_capture_imminent, material_leaf_eval)
    if king_aware_leaf_enabled():
        value = king_capture_imminent(board, perspective)
        if value is not None:
            return value
    return material_leaf_eval(board, perspective)

def bootstrap_leaf_value(evaluator, board, perspective):
    turn = CURRENT
    end = getattr(turn, 'bootstrap_evaluation_end', None)
    if not (ENABLE_BOOTSTRAP_BLUEPRINT and bounded_bootstrap_active()
            and end is not None and turn.solution is None):
        return evaluator.evaluate(board, perspective)
    # Preserve exact cached values, cheap terminal/invalid-board handling, and
    # the outer CarryoverBlueprint's existing solved values and C.1 max floor.
    from fow_chess.cfr.leaf_eval_stockfish import king_aware_leaf_enabled, king_capture_imminent
    if (evaluator._eval_cache.get((board.epd(), perspective)) is not None
            or not board.is_valid()
            or (king_aware_leaf_enabled() and king_capture_imminent(board, perspective) is not None)):
        turn.bootstrap_blueprint_cached = getattr(turn, 'bootstrap_blueprint_cached', 0)+1
        return evaluator.evaluate(board, perspective)
    if time.monotonic() < end:
        turn.bootstrap_operation_deadline = end
        try:
            value = evaluator.evaluate(board, perspective)
            turn.bootstrap_blueprint_evaluated = getattr(turn, 'bootstrap_blueprint_evaluated', 0)+1
            return value
        except BudgetExpired as error:
            if str(error) not in ('whole-turn search deadline',
                    'Stockfish turn deadline; stop requested',
                    'Stockfish drain deferred to next turn'):
                raise
            if time.monotonic() < turn.bootstrap_evaluation_end:
                raise
            turn.bootstrap_blueprint_cancelled = getattr(turn, 'bootstrap_blueprint_cancelled', 0)+1
        finally:
            turn.bootstrap_operation_deadline = None
    turn.bootstrap_blueprint_material = getattr(turn, 'bootstrap_blueprint_material', 0)+1
    # This approximation is deliberately NOT inserted in the Stockfish cache.
    return bootstrap_material_value(board, perspective)

def bootstrap_blueprint_report(turn):
    return dict(enabled=ENABLE_BOOTSTRAP_BLUEPRINT,
        evaluated=getattr(turn,'bootstrap_blueprint_evaluated',0),
        material=getattr(turn,'bootstrap_blueprint_material',0),
        cachedOrTerminal=getattr(turn,'bootstrap_blueprint_cached',0),
        cancelled=getattr(turn,'bootstrap_blueprint_cancelled',0))
'''

def patch_source(source):
    p=source/'src/fow_bounded.py';s=p.read_text();assert 'ENABLE_BOOTSTRAP_BLUEPRINT' not in s
    s+=RUNTIME;compile(s,str(p),'exec');p.write_text(s)
    p=source/'src/fow_chess/cfr/blueprint.py';s=p.read_text()
    s=replace(s,'        return self._sf.evaluate(world, self._opp)',
        '        import fow_bounded\n        return fow_bounded.bootstrap_leaf_value(self._sf, world, self._opp)')
    s=replace(s,'            sf_opp = self._sf.evaluate(world, self._opp)',
        '            import fow_bounded\n            sf_opp = fow_bounded.bootstrap_leaf_value(self._sf, world, self._opp)')
    compile(s,str(p),'exec');p.write_text(s)

def build(base,source,out,memory=True):
    label=LABEL if memory else PARENT_LABEL;archive=out/(ARCHIVE if memory else PARENT_ARCHIVE)
    with ZipFile(base) as src,ZipFile(archive,'x') as dst:
        manifest=index(src)
        changes={f'correctness/source/src/{n}':(source/'src'/n).read_bytes()
                 for n in ('fow_bounded.py','fow_chess/cfr/blueprint.py')}
        name='benchmarks/misty_catastrophe_shortcircuit/policy.py'
        s=replace(src.read(name).decode(),'        fow_bounded.ENABLE_MEMORY_GROWTH = True',
            f'        fow_bounded.ENABLE_MEMORY_GROWTH = {memory}') if not memory else src.read(name).decode()
        changes[name]=replace(s,'        fow_bounded.ENABLE_BOUNDED_BOOTSTRAP = True',
            '        fow_bounded.ENABLE_BOUNDED_BOOTSTRAP = True\n        fow_bounded.ENABLE_BOOTSTRAP_BLUEPRINT = True').encode()
        name='benchmarks/misty_deadline_contract/adapter.py'
        changes[name]=replace(src.read(name).decode(),"        row['boundedBootstrap']",
            "        row['bootstrapBlueprint'] = runtime.bootstrap_blueprint_report(turn)\n        row['boundedBootstrap']").encode()
        changes['launch.py']=replace(src.read('launch.py').decode(),manifest['candidate'],label).encode()
        for name,blob in changes.items():
            compile(blob,name,'exec');manifest['files'][name]=dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest())
        manifest.update(candidate=label,baseArchiveSha256=sha(base),memoryGrowth=memory,bootstrapBlueprint=True,
                        experimental=True,arenaValidated=False)
        changes['package-manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
        for e in src.infolist():dst.writestr(copy(e),changes.get(e.filename,src.read(e)))
    with ZipFile(base) as old,ZipFile(archive) as new:
        assert old.namelist()==new.namelist()
        assert {n for n in old.namelist() if old.read(n)!=new.read(n)}==set(changes)
        assert all(old.read(n)==new.read(n) for n in old.namelist() if n.endswith('.so') or n.endswith('/stockfish'))
    unpack(archive,out/'package',sha(archive))
    return dict(archive=str(archive.relative_to(ROOT)),sha256=sha(archive),label=label,
                nativeAndEvaluatorUnchanged=True,changedFiles=sorted(changes))
