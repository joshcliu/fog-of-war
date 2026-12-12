"""Larger private-support validation of instance-local native exchange guards."""
import argparse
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
from benchmarks.misty_native_exchange.patch import install, GUARDS


def read(path):
    return json.loads(Path(path).read_text())


def compare(plan, out):
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(read(ROOT/plan['manifest'])['stockfish'], enabled=True)
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from fow_chess.cfr import gt_cfr
    from fow_chess.engine_profile import PROFILES
    PROFILES['v1.6'].apply_process_flags()
    for f in plan['prerequisites']:
        assert read(ROOT/f)['passed']
    kernel = ROOT/plan['library']
    assert sha(kernel) == plan['librarySha256']
    cases = read(ROOT/plan['cases'])
    assert len(cases) == 35
    # Revalidate every case's legal actions. Non-synthetic cases must agree with
    # their preserved private observation in every exported support board.
    originals = {Path(f).stem:read(ROOT/f) for f in plan['privateCases']}
    for case in cases:
        source = None if case['synthetic'] else originals[case['id'].split(':')[0]]
        for fen in case['roots']:
            board = FowBoard(fen)
            assert board.turn == case['side']
            assert set(case['legal']) == {m.uci() for m in fow_moves(board)}
            if source is not None:
                assert observation(board, case['side']) == source['observation']
        assert case['move'] in case['legal']
    original_methods = {name:getattr(engine_v2.EngineV2, name) for name in GUARDS}
    parent_mmg = gt_cfr._max_opponent_material_gain
    full = []; timed = []; cancel = []

    def invoke(case, enabled, seconds=None, interrupt=None):
        pool = RecordedPool(case['roots'])
        engine = SimpleNamespace(enumerator=pool, perspective=case['side'],
            rng=random.Random(plan['seed']), _hv_prune_adaptive=None, _hv_prune_tau=None,
            _hv_prune_pref=None, _hv_prune_pmax=None, _hv_prune_king_floor=None)
        before = set(vars(engine)); rng_before = engine.rng.getstate()
        exchange = install(engine, engine_v2, kernel, enabled=enabled)
        assert set(vars(engine))-before == (set(GUARDS) if enabled else set())
        for name in GUARDS:
            assert getattr(engine_v2.EngineV2, name) is original_methods[name]
        actions = [chess.Move.from_uci(m) for m in sorted(case['legal'])]
        values = {m:.08*(i/max(1,len(actions)-1)-.5) for i,m in enumerate(actions)}
        move = chess.Move.from_uci(case['move'])
        real_check = runtime.guard_check
        checks = parent_calls = 0

        def guarded():
            nonlocal checks
            checks += 1
            if interrupt is not None and checks >= interrupt:
                engine.rng.random()
                raise runtime.BudgetExpired('injected native guard cancellation')
            real_check()

        def counted(*args):
            nonlocal parent_calls
            parent_calls += 1
            return parent_mmg(*args)

        start = time.monotonic()
        end = float('inf') if seconds is None else start+seconds+.01
        with patch.object(runtime, 'guard_check', guarded), \
             patch.object(gt_cfr, '_max_opponent_material_gain', counted), \
             runtime.Turn(end,end,0,'broad-native-exchange',phase='commit') as turn:
            first = (engine._commit_material_check(move, values) if enabled else
                     original_methods['_commit_material_check'](engine,move,values))
            args = (first, values, float(os.environ.get('FOW_HV_PRUNE_FRAC','0')), {move:1.})
            last = (engine._catastrophe_prune(*args) if enabled else
                    original_methods['_catastrophe_prune'](engine,*args))
        elapsed = time.monotonic()-start
        assert runtime.CURRENT is None and gt_cfr._max_opponent_material_gain is parent_mmg
        assert engine.rng.getstate() == rng_before
        assert len(turn.guards) == 2 and last.uci() in case['legal']
        assert all(g['completed'] or g['input']==g['output'] for g in turn.guards)
        if seconds is not None:
            assert elapsed <= seconds+plan['maximumDeadlineOvershootSeconds']
        assert elapsed <= plan['maximumCallSeconds']
        if enabled:
            assert parent_calls == 0, 'Native instance accidentally used global Python evaluator'
        return dict(move=last.uci(), stages=[(g['input'],g['output']) for g in turn.guards],
            completed=all(g['completed'] for g in turn.guards),
            stageCompleted=[g['completed'] for g in turn.guards], seconds=elapsed,
            calls=exchange.calls if enabled else parent_calls, samples=pool.samples)

    for case in cases:
        trials = [(a,invoke(case,a)) for a in (False,True,True,False)]
        assert all(r['completed'] for _,r in trials)
        for key in ('move','stages','samples','calls'):
            assert all(r[key]==trials[0][1][key] for _,r in trials), (case['id'],key)
        full.append(dict(id=case['id'], synthetic=case['synthetic'], original=case['original'],
            worlds=len(case['roots']), input=case['move'], move=trials[0][1]['move'],
            baselineSeconds=statistics.median(r['seconds'] for a,r in trials if not a),
            nativeSeconds=statistics.median(r['seconds'] for a,r in trials if a),
            calls=trials[0][1]['calls'], completedParity=True))
        save(out/'full.json',full)
        if case['original'] and not case['synthetic']:
            for seconds in plan['deadlinesSeconds']:
                for order, arms in enumerate(((False,True),(True,False))):
                    pair={('native' if a else 'baseline'):invoke(case,a,seconds) for a in arms}
                    if all(r['completed'] for r in pair.values()):
                        assert pair['native']['move']==pair['baseline']['move']
                    timed.append(dict(id=case['id'], seconds=seconds, order=order,
                        baselineComplete=pair['baseline']['completed'],nativeComplete=pair['native']['completed'],
                        baselineMove=pair['baseline']['move'],nativeMove=pair['native']['move']))
                    save(out/'deadlines.json',timed)
    large = next(c for c in cases if not c['synthetic'] and len(c['roots'])==1000)
    for at in (1,2,5,25):
        for enabled in (False,True):
            r=invoke(large,enabled,interrupt=at)
            assert not r['completed'] and r['move']==large['move']
            cancel.append(dict(native=enabled,at=at,passed=True))
    save(out/'cancellations.json',cancel)
    private=[r for r in full if not r['synthetic']]
    ratio=sum(r['nativeSeconds'] for r in private)/sum(r['baselineSeconds'] for r in private)
    extra=sum(not r['baselineComplete'] and r['nativeComplete'] for r in timed)
    reverse=sum(r['baselineComplete'] and not r['nativeComplete'] for r in timed)
    return dict(passed=ratio<=.8 and extra-reverse>=4,integrityPassed=True,cases=len(cases),
        privateSources=len(originals),maxWorlds=max(r['worlds'] for r in full),
        elapsedRatio=ratio,extraCompletions=extra,fewerCompletions=reverse,deadlinePairs=len(timed),
        cancellationChecks=len(cancel),instanceIsolation=True,defaultOffIdentity=True,
        librarySha256=sha(kernel),strengthEvidence=False,newGames=0,automaticGameLaunch=False)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--child',action='store_true');args=parser.parse_args();plan=read(args.plan)
    out=ROOT/plan['output']
    if args.child:
        save(out/'gate.json',compare(plan,out));return
    with locked_job(args.plan) as job:
        job.run('broad-comparison',[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),
                '--child'],plan['processSeconds'])
        job.record(mechanismGatePassed=read(out/'gate.json')['passed'])


if __name__=='__main__':
    main()
