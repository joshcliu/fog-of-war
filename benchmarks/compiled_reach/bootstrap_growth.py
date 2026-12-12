"""Bound optional root evaluation before the first complete search policy.

Every sampled root remains represented. Only its unfinished evaluator call is
discarded; the existing material leaf rule initializes that root atomically.
"""
from copy import copy
import hashlib
import json
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, sha, unpack

LABEL = 'Fogitos Memory Growth 128 RC2'
PARENT_LABEL = 'Fogitos Bounded Initialization 128 RC1'
ARCHIVE = 'fogitos-memory-growth-128-rc2.zip'
PARENT_ARCHIVE = 'fogitos-bounded-initialization-128-rc1.zip'

RUNTIME = '''

ENABLE_BOUNDED_BOOTSTRAP = False

_limit_before_bootstrap = limit
def limit():
    end = _limit_before_bootstrap()
    soft = getattr(CURRENT, 'bootstrap_operation_deadline', None)
    return min(end, soft) if end is not None and soft is not None else end

def bounded_bootstrap_active():
    return ENABLE_BOUNDED_BOOTSTRAP and anytime_growth_active()

def seed_search_root(eng, rid, evaluator, perspective, rules, persp_white):
    turn = CURRENT
    if not hasattr(turn, 'bootstrap_evaluation_end'):
        now = time.monotonic()
        # A fraction of the actual remaining allowance, not a fixed root count.
        turn.bootstrap_evaluation_end = now + max(0., turn.search_deadline-now)*.5
        turn.bootstrap_start = now
        turn.bootstrap_evaluated = turn.bootstrap_material = turn.bootstrap_cancelled = 0
        turn.bootstrap_roots = 0
    board = rules.board_from_fen(eng.node_fen(rid))
    values = {}
    if time.monotonic() < turn.bootstrap_evaluation_end and rules.is_search_valid(board):
        turn.bootstrap_operation_deadline = turn.bootstrap_evaluation_end
        try:
            values = evaluator.evaluate_children(board, perspective)
            turn.bootstrap_evaluated += 1
        except BudgetExpired as error:
            # A normal soft deadline can use material; a dead engine, bad UCI,
            # corruption or unrelated exception must still fail the study.
            if str(error) not in ('whole-turn search deadline',
                    'Stockfish turn deadline; stop requested',
                    'Stockfish drain deferred to next turn'):
                raise
            if time.monotonic() < turn.bootstrap_evaluation_end:
                raise
            turn.bootstrap_cancelled += 1
        finally:
            turn.bootstrap_operation_deadline = None
    if not values:
        turn.bootstrap_material += 1
    # Use the ordinary hard deadline here. No tree mutation occurs while the
    # optional evaluator deadline is active, so expiry cannot double-expand.
    count = finish_expansion(eng, rid, values, perspective, rules, persp_white)
    turn.bootstrap_roots += 1
    turn.bootstrap_seconds = time.monotonic()-turn.bootstrap_start
    return count

def bootstrap_report(turn):
    return dict(enabled=ENABLE_BOUNDED_BOOTSTRAP,
        roots=getattr(turn, 'bootstrap_roots', 0),
        evaluated=getattr(turn, 'bootstrap_evaluated', 0),
        material=getattr(turn, 'bootstrap_material', 0),
        cancelled=getattr(turn, 'bootstrap_cancelled', 0),
        seconds=getattr(turn, 'bootstrap_seconds', 0.),
        remainingFraction=.5)
'''


def patch_source(source):
    path=source/'src/fow_bounded.py'
    code=path.read_text();assert 'ENABLE_BOUNDED_BOOTSTRAP' not in code
    code+=RUNTIME;compile(code,str(path),'exec');path.write_text(code)
    path=source/'src/fow_chess/cfr/gt_cfr.py'
    code=replace(path.read_text(),
        '            sz += _rust_expand_and_seed(eng, rid, stockfish_eval, perspective, rules, persp_white)',
        '''            sz += (_bounded.seed_search_root(eng, rid, stockfish_eval, perspective, rules, persp_white)
                   if _bounded.bounded_bootstrap_active() else
                   _rust_expand_and_seed(eng, rid, stockfish_eval, perspective, rules, persp_white))''')
    compile(code,str(path),'exec');path.write_text(code)


def build(base, source, out, memory=True):
    label=LABEL if memory else PARENT_LABEL
    archive=out/(ARCHIVE if memory else PARENT_ARCHIVE)
    with ZipFile(base) as src, ZipFile(archive,'x') as dst:
        manifest=index(src)
        changes={f'correctness/source/src/{name}':(source/'src'/name).read_bytes()
                 for name in ('fow_bounded.py','fow_chess/cfr/gt_cfr.py')}
        name='benchmarks/misty_catastrophe_shortcircuit/policy.py'
        code=replace(src.read(name).decode(), '        fow_bounded.ENABLE_MEMORY_GROWTH = True',
             f'        fow_bounded.ENABLE_MEMORY_GROWTH = {memory}\n        fow_bounded.ENABLE_BOUNDED_BOOTSTRAP = True')
        changes[name]=code.encode()
        name='benchmarks/misty_deadline_contract/adapter.py'
        changes[name]=replace(src.read(name).decode(), "        row['memoryGrowth']", 
            "        row['boundedBootstrap'] = runtime.bootstrap_report(turn)\n        row['memoryGrowth']").encode()
        changes['launch.py']=replace(src.read('launch.py').decode(),manifest['candidate'],label).encode()
        for name,blob in changes.items():
            compile(blob,name,'exec')
            manifest['files'][name]=dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest())
        manifest.update(candidate=label,baseArchiveSha256=sha(base),memoryGrowth=memory,
                        boundedBootstrap=True,experimental=True,arenaValidated=False)
        changes['package-manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
        for entry in src.infolist():dst.writestr(copy(entry),changes.get(entry.filename,src.read(entry)))
    with ZipFile(base) as old, ZipFile(archive) as new:
        assert old.namelist()==new.namelist()
        assert {n for n in old.namelist() if old.read(n)!=new.read(n)}==set(changes)
        assert all(old.read(n)==new.read(n) for n in old.namelist() if n.endswith('.so') or n.endswith('/stockfish'))
    unpack(archive,out/'package',sha(archive))
    return dict(archive=str(archive.relative_to(ROOT)),sha256=sha(archive),label=label,
                nativeAndEvaluatorUnchanged=True,changedFiles=sorted(changes))
