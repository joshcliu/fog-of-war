"""Historical-private guard inputs; exact completion, work and cancellation tests."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import random
import statistics
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_lazy_material.probe import RecordedPool


def read(path):
    return json.loads(Path(path).read_text())


def check(plan, out):
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(read(ROOT/plan['manifest'])['stockfish'], enabled=True)
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from fow_chess.cfr import gt_cfr
    from fow_chess.engine_profile import PROFILES
    from benchmarks.misty_material_shortcircuit.patch import make_shortcircuit
    PROFILES['v1.6'].apply_process_flags()
    parent = engine_v2.EngineV2._commit_material_check
    candidate = make_shortcircuit(engine_v2)
    cases = []
    for filename in plan['privateCases']:
        source = read(ROOT/filename)
        for fen in source['selectedFens']:
            board = FowBoard(fen)
            assert board.turn == source['side'] and observation(board, source['side']) == source['observation']
        risks = {m:r['fraction'] for m,r in source['risk'].items() if r['fraction'] is not None}
        choices = [source['chosen'], min(risks, key=lambda m:(risks[m], m)),
                   min(risks, key=lambda m:(-risks[m], m))]
        for move in dict.fromkeys(choices):
            cases.append(dict(id=Path(filename).stem+':'+move, side=source['side'], roots=source['selectedFens'],
                legal=source['legalMoves'], move=move, synthetic=False, original=move == source['chosen']))
    for i, fixture in enumerate(plan['synthetic']):
        for mirror in (False, True):
            board = FowBoard(fixture['fen']); move = chess.Move.from_uci(fixture['move'])
            if mirror:
                board = FowBoard(board.mirror().fen(en_passant='xfen'))
                move = chess.Move(chess.square_mirror(move.from_square), chess.square_mirror(move.to_square), move.promotion)
            legal = sorted(m.uci() for m in fow_moves(board)); assert move.uci() in legal
            cases.append(dict(id=f'synthetic-{i}-{mirror}', side=board.turn, roots=[board.fen(en_passant='xfen')],
                legal=legal, move=move.uci(), synthetic=True, original=True))
    save(out/'cases.json', cases)
    real_mmg = gt_cfr._max_opponent_material_gain
    real_check = runtime.guard_check

    def invoke(case, fn, seconds=None, interrupt=None, overrides=None):
        pool = RecordedPool(case['roots'])
        engine = SimpleNamespace(enumerator=pool, perspective=case['side'], rng=random.Random(plan['seed']))
        before = engine.rng.getstate(); see = checks = 0
        actions = [chess.Move.from_uci(m) for m in sorted(case['legal'])]
        values = {m:.08*(i/max(1,len(actions)-1)-.5) for i,m in enumerate(actions)}
        def counted(*args):
            nonlocal see
            see += 1; return real_mmg(*args)
        def guarded():
            nonlocal checks
            checks += 1
            if interrupt is not None and checks >= interrupt:
                engine.rng.random()
                raise runtime.BudgetExpired('injected material cancellation')
            real_check()
        start = time.monotonic(); end = float('inf') if seconds is None else start+seconds+.01
        with patch.dict(os.environ, overrides or {}), patch.object(gt_cfr, '_max_opponent_material_gain', counted), \
             patch.object(runtime, 'guard_check', guarded), \
             runtime.Turn(end, end, 0, 'material-private-input', phase='commit') as turn:
            move = fn(engine, chess.Move.from_uci(case['move']), values)
        elapsed = time.monotonic()-start
        assert engine.rng.getstate() == before and runtime.CURRENT is None and len(turn.guards) == 1
        complete = turn.guards[0]['completed']
        assert move.uci() in case['legal']
        if not complete: assert move.uci() == case['move']
        assert elapsed <= plan['maximumCallSeconds']
        if seconds is not None: assert elapsed <= seconds+plan['maximumDeadlineOvershootSeconds']
        return dict(move=move.uci(), completed=complete, seconds=elapsed, seeCalls=see,
                    checks=checks, samples=pool.samples)

    full = []; timed = []; branches = []; cancellations = []
    for i, case in enumerate(cases):
        trials = [(arm, invoke(case, parent if arm == 'parent' else candidate))
                  for arm in ('parent','candidate','candidate','parent')]
        assert all(r['completed'] for _,r in trials)
        assert len({r['move'] for _,r in trials}) == 1
        assert all(r['samples'] == trials[0][1]['samples'] for _,r in trials)
        row = dict(id=case['id'], worlds=len(case['roots']), synthetic=case['synthetic'],
            original=case['original'], input=case['move'], output=trials[0][1]['move'])
        for arm in ('parent','candidate'):
            selected = [r for a,r in trials if a == arm]
            assert selected[0]['seeCalls'] == selected[1]['seeCalls']
            row[arm+'SeeCalls'] = selected[0]['seeCalls']
            row[arm+'Seconds'] = statistics.median(r['seconds'] for r in selected)
        full.append(row); save(out/'full-completion.json', full)
        if case['original'] and not case['synthetic']:
            for seconds in plan['deadlinesSeconds']:
                order = ('parent','candidate') if i % 2 == 0 else ('candidate','parent')
                pair = {arm:invoke(case, parent if arm == 'parent' else candidate, seconds=seconds) for arm in order}
                for result in pair.values(): result.pop('samples')
                timed.append(dict(id=case['id'], seconds=seconds, **pair))
                save(out/'deadline-results.json', timed)
    for case in [c for c in cases if c['synthetic']]:
        for overrides in ({'FOW_COMMIT_KING_ONLY':'1'}, {'FOW_COMMIT_KING_GAP':'99'},
                          {'FOW_COMMIT_KING_FRAC':'0'}, {'FOW_COMMIT_KING_GAP':'0'}):
            a = invoke(case,parent,overrides=overrides); b = invoke(case,candidate,overrides=overrides)
            assert a['completed'] and b['completed'] and a['move'] == b['move'] and a['samples'] == b['samples']
            branches.append(dict(id=case['id'], overrides=overrides, passed=True))
    development = next(c for c in cases if not c['synthetic'] and len(c['roots']) == 1000)
    for at in (1,2,5,25):
        for name, fn in [('parent',parent), ('candidate',candidate)]:
            result = invoke(development, fn, interrupt=at)
            assert not result['completed'] and result['move'] == development['move']
            cancellations.append(dict(at=at, arm=name, passed=True))
    save(out/'branches.json', branches); save(out/'cancellations.json', cancellations)
    private = [r for r in full if not r['synthetic']]
    ratio = sum(r['candidateSeeCalls'] for r in private)/sum(r['parentSeeCalls'] for r in private)
    wall_ratio = sum(r['candidateSeconds'] for r in private)/sum(r['parentSeconds'] for r in private)
    rescued = sum(not r['parent']['completed'] and r['candidate']['completed'] for r in timed)
    reverse = sum(r['parent']['completed'] and not r['candidate']['completed'] for r in timed)
    redirects = sum(r['input'] != r['output'] for r in full)
    assert engine_v2.EngineV2._commit_material_check is parent
    return dict(completed=True, integrityPassed=True,
        passed=ratio <= .75 and wall_ratio <= 1.05 and rescued >= 1 and reverse == 0 and redirects >= 4,
        cases=len(cases), privateSources=len(plan['privateCases']), comparisons=len(full),
        redirectingComparisons=redirects, seeCallRatio=ratio, elapsedRatio=wall_ratio,
        deadlinePairs=len(timed), extraCompleteChecks=rescued, reverseCases=reverse,
        cancellationChecks=len(cancellations), branchChecks=len(branches), newGames=0,
        strengthEvidence=False, independentHeldOut=False, combinedWithCatastropheShortcut=False,
        limitations=plan['limitations'])


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--child', action='store_true'); args = parser.parse_args(); plan = read(args.plan)
    out = ROOT/plan['output']
    if args.child: save(out/'gate.json', check(plan, out)); return
    with locked_job(args.plan) as job:
        job.run('guard-comparison', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(), '--child'],
                plan['processSeconds'])
        job.record(mechanismGatePassed=read(out/'gate.json')['passed'])


if __name__ == '__main__':
    main()
