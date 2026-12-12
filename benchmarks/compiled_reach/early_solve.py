"""Package the two-stage root search with an isolated, short first solve."""
from copy import copy
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import sha, unpack

LABEL = 'Fogitos Early Solve 128 RC1'
ARCHIVE = 'fogitos-early-solve-128-rc1.zip'

RUNTIME = """

ENABLE_EARLY_SOLVE = False


def early_then_wide(solver, boards, **kwargs):
    global CURRENT
    outer = CURRENT
    if not ENABLE_EARLY_SOLVE or not deadline_refinement_active() or len(boards) <= 8:
        return solver(boards, **kwargs)
    import random
    from fow_chess.p_enum import belief_fen
    start = time.monotonic()
    duration = min(.18, .25 * max(0., outer.search_deadline - start))
    early = Turn(start + duration, start + .8 * duration, outer.endpoint, outer.digest)
    early.legal_moves = outer.legal_moves
    early.enumerator = outer.enumerator
    early.perspective = outer.perspective
    early.private_king = outer.private_king
    early.decision_callback = outer.decision_callback
    early.commits, early.guards = [], []
    early.early_solve_only = True
    rng = random.Random(0)
    rng.setstate(kwargs['rng'].getstate())
    options = dict(kwargs, rng=rng, eq_engine=None, carryover_infosets=False,
                   carryover_subtree=False, root_carryover_ids=None,
                   time_budget_seconds=duration)
    outer.early_info = dict(attempted=True, wideRoots=len(boards), roots=8,
                            allowance=duration, ready=False, used=False)
    CURRENT = early
    try:
        try:
            solver(boards[:8], **options)
        except BudgetExpired as error:
            outer.early_info['deadlineReason'] = str(error)
            # Only keep a policy that completed its independent king scan.
            pass
        kept = getattr(early, 'fully_checked_decision', None)
        if kept is not None:
            sol = early.solution
            if not sol or sol.n_roots != 8 or kept['iterations'] != sol.iterations or sol.iterations <= 0:
                raise ValueError('inconsistent early solution')
            fens = [belief_fen(board) for board in boards[:8]]
            outer.early_saved = (kept, sol, fens)
            outer.early_info.update(ready=True, move=kept['move'].uci(), passes=sol.iterations,
                                    endpoint=early.endpoint, digest=early.digest)
    finally:
        CURRENT = outer
        outer.early_info['seconds'] = time.monotonic() - start
    return solver(boards, **kwargs)


def use_early_decision(turn, engine):
    kept, solution, fens = turn.early_saved
    turn.enumerator.validate(turn.enumerator.snapshot)
    if (kept['endpoint'], kept['digest']) != (turn.endpoint, turn.digest):
        raise ValueError('early policy belongs to another observation')
    if kept['move'] not in turn.legal_moves:
        raise ValueError('early policy is not legal at this endpoint')
    turn.fully_checked_decision = dict(kept, kind='early_king_checked_policy')
    chosen = restore_checked_decision()
    engine.last_solution, engine.last_root_fens = solution, fens
    engine._prev_root_ids = None
    turn.solution, turn.interrupted = solution, True
    turn.early_info['used'] = True
    return chosen
"""


def build(base, out):
    archive = out / ARCHIVE
    with ZipFile(base) as src, ZipFile(archive, 'x') as dst:
        manifest = index(src)
        prefix = 'correctness/source/src/'
        changes = {}
        runtime = prefix + 'fow_bounded.py'
        changes[runtime] = src.read(runtime).decode() + RUNTIME
        engine = prefix + 'fow_chess/engine_v2.py'
        changes[engine] = replace(src.read(engine).decode(),
            '            solution = solve_multiroot_rust_tree(',
            '            solution = _bounded.early_then_wide(solve_multiroot_rust_tree,')
        guard = 'benchmarks/misty_catastrophe_shortcircuit/patch.py'
        changes[guard] = replace(src.read(guard).decode(), hashlib.sha256(src.read(engine)).hexdigest(),
                                 hashlib.sha256(changes[engine].encode()).hexdigest())
        solver = prefix + 'fow_chess/cfr/gt_cfr.py'
        anchor = '                _bounded.checkpoint(_bounded_readout())\n\n        if _bounded.expansion_budget_available'
        changes[solver] = replace(src.read(solver).decode(), anchor,
            '                _bounded.checkpoint(_bounded_readout())\n'
            "                if getattr(_bounded.CURRENT, 'early_solve_only', False):\n"
            '                    return _bounded.CURRENT.solution\n\n        if _bounded.expansion_budget_available')
        policy = 'benchmarks/misty_catastrophe_shortcircuit/policy.py'
        changes[policy] = replace(src.read(policy).decode(), '        fow_bounded.ENABLE_FAST_MATERIAL = True',
            '        fow_bounded.ENABLE_FAST_MATERIAL = True\n        fow_bounded.ENABLE_EARLY_SOLVE = True')
        adapter = 'benchmarks/misty_deadline_contract/adapter.py'
        adapter_source = replace(src.read(adapter).decode(), '            if turn.interrupted:',
            """            if (getattr(turn, 'early_saved', None) and source != 'book'
                    and not getattr(turn, 'fully_checked_decision', None)
                    and not (error and error.startswith('search integrity:'))):
                chosen = runtime.use_early_decision(turn, self.strategy._engine)
                source = 'search_checkpoint'
                self.decision = (self.enum.snapshot, chosen.uci())
            if turn.interrupted:""")
        changes[adapter] = replace(adapter_source, "        row['fastMaterial'] =",
            "        row['earlySolve'] = getattr(turn, 'early_info', dict(attempted=False, ready=False, used=False))\n"
            "        row['fastMaterial'] =")
        changes['launch.py'] = replace(src.read('launch.py').decode(), manifest['candidate'], LABEL)
        for name, source in changes.items():
            compile(source, name, 'exec')
            blob = source.encode()
            changes[name] = blob
            manifest['files'][name] = dict(sha256=hashlib.sha256(blob).hexdigest(), bytes=len(blob))
        manifest.update(candidate=LABEL, baseArchiveSha256=sha(base), earlySolve=True,
                        experimental=True, arenaValidated=False)
        changes['package-manifest.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
        for entry in src.infolist():
            dst.writestr(copy(entry), changes[entry.filename] if entry.filename in changes else src.read(entry))
    unpack(archive, out / 'package', sha(archive))
    return dict(label=LABEL, sha256=sha(archive), changedFiles=sorted(changes))
