"""Private fixed-input guard comparison, not a game or full-turn replay."""
import argparse
from collections import Counter
import json
import math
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


def read(path): return json.loads(Path(path).read_text())


def export(plan, out):
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from referee import FowBoard, observation
    cases = []
    for group in plan['streams']:
        replay = read(ROOT/group['replay'])
        metrics = [json.loads(v) for v in (ROOT/group['metrics']).read_text().splitlines()]
        wires = {e['ply']: e['text'] for e in replay['protocol']['events']
                 if e['direction'] == 'input' and e['side'] == group['side']
                 and len(e['text']) == 64 and set(e['text']) <= set('?-PNBRQKpnbrqk')}
        history = PrivateHistory(group['side'] == 'white'); last = -1; eligible = []
        for row in metrics:
            while last < row['ply']:
                last += 1; history.accept(wires[last])
            audit_decision(row, history.current, group['side'])
            guards = [g for g in row['guards'] if g['name'] == '_commit_material_check']
            if row['source'] != 'search' or not row['roots'] or not guards:
                continue
            legal = {m.uci() for m in history.legal_moves()}
            values = row['kingGuard']['values']
            assert set(values) <= legal and all(math.isfinite(v) for v in values.values())
            # Exclude upstream king-to-rook castling encodings from this
            # canonical-input microbenchmark; no conversion is being tested.
            if guards[0]['input'] not in legal:
                continue
            for fen in row['roots']:
                b = FowBoard(fen)
                assert b.turn == history.side and observation(b, history.side) == history.current
            eligible.append(dict(id=group['id']+'-'+str(row['ply']), split=group['split'],
                ply=row['ply'], side=group['side'], observation=history.current,
                roots=row['roots'], values=values, move=guards[0]['input'],
                legal=sorted(legal), sourceMetrics=group['metrics']))
        if 'plies' in group:
            selected = [r for r in eligible if r['ply'] in group['plies']]
            assert len(selected) == len(group['plies'])
        else:
            offset = group.get('indexOffset', 0)
            indexes = [offset, len(eligible)//3+offset,
                       2*len(eligible)//3+offset, len(eligible)-1-offset]
            assert len(set(indexes)) == 4
            assert all(0 <= i < len(eligible) for i in indexes)
            selected = [eligible[i] for i in indexes]
        cases.extend(selected)
    assert len(cases) == 18 and len({r['id'] for r in cases}) == 18
    save(out/'inputs.json', dict(cases=cases, refereeTruthIncluded=False,
        limitation='Recorded search roots and canonical action values re-used as fixed guard inputs; '
        'not the original 1000-world guard sample, exact original guard invocation, or full-turn replay.'))
    return dict(passed=True, cases=len(cases), privateSha256=sha(out/'inputs.json'))


class RecordedPool:
    def __init__(self, fens): self.fens = tuple(fens); self.size = len(fens); self.samples = []
    def sample_root_fens(self, *, n, rng):
        result = [self.fens[i] for i in rng.sample(range(self.size), min(n, self.size))]
        self.samples.append(result)
        return result


def compare(plan, out):
    manifest = read(ROOT/plan['manifest'])
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(manifest['stockfish'], enabled=True)
    import chess
    import fow_bounded as runtime
    from fow_chess import engine_v2 as engine_module
    from fow_chess.engine_profile import PROFILES
    from fow_chess.cfr import gt_cfr
    from benchmarks.misty_lazy_material.patch import make_lazy
    PROFILES['v1.6'].apply_process_flags()
    assert os.environ['FOW_COMMIT_KING_GAP'] == '0.2'
    assert os.environ['FOW_COMMIT_VALUE_GAP'] == '0.3'
    original = engine_module.EngineV2._commit_material_check
    candidate = make_lazy(engine_module)
    assert engine_module.EngineV2._commit_material_check is original
    seal = read(out/'export-result.json')
    assert seal['privateSha256'] == sha(out/'inputs.json')
    cases = read(out/'inputs.json')['cases']
    real_mmg = gt_cfr._max_opponent_material_gain
    full = []; timed = []; cancelled = []

    def invoke(case, fn, seconds=None, interrupt=None, king_only=False):
        pool = RecordedPool(case['roots'])
        engine = SimpleNamespace(enumerator=pool, perspective=case['side']=='white', rng=random.Random(2130001))
        before = engine.rng.getstate(); calls = []; checks = 0
        move = chess.Move.from_uci(case['move'])
        values = {chess.Move.from_uci(m):v for m,v in case['values'].items()}
        real_check = runtime.guard_check
        def counted(board, perspective, cp):
            calls.append((board.fen(), perspective, cp))
            return real_mmg(board, perspective, cp)
        def check():
            nonlocal checks
            checks += 1
            if interrupt is not None and checks >= interrupt:
                # Exercise the frozen atomic wrapper's restoration, not just a
                # no-mutation path. This mutation exists only in fault injection.
                engine.rng.random()
                raise runtime.BudgetExpired('injected cancellation')
            real_check()
        start = time.monotonic()
        end = float('inf') if seconds is None else start+seconds+.01
        turn = runtime.Turn(end, end, 0, 'fixed-private-guard-diagnostic', phase='commit')
        with patch.dict(os.environ, {'FOW_COMMIT_KING_ONLY':'1' if king_only else '0'}), \
                patch.object(gt_cfr, '_max_opponent_material_gain', counted), \
                patch.object(runtime, 'guard_check', check), turn:
            result = fn(engine, move, values)
        elapsed = time.monotonic()-start
        assert runtime.CURRENT is None and engine.rng.getstate() == before
        assert len(turn.guards) == 1 and not turn.guard_active
        completed = turn.guards[0]['completed']
        assert result.uci() in case['legal']
        if not completed: assert result == move
        if seconds is not None: assert elapsed <= seconds+.05
        return dict(move=result.uci(), completed=completed, seconds=elapsed, seeCalls=len(calls),
                    checks=checks, samples=pool.samples), Counter(calls)

    for case in cases:
        trials = []
        for arm in ('parent', 'lazy', 'lazy', 'parent'):
            result, calls = invoke(case, original if arm == 'parent' else candidate)
            assert result['completed']
            trials.append((arm,result,calls))
        assert len({r['move'] for _,r,_ in trials}) == 1
        assert all(r['samples'] == trials[0][1]['samples'] for _,r,_ in trials)
        assert trials[0][2] == trials[3][2] and trials[1][2] == trials[2][2]
        assert not (trials[1][2] - trials[0][2]), 'New exchange evaluations introduced'
        full.append(dict(id=case['id'], split=case['split'], worlds=len(case['roots']),
            move=trials[0][1]['move'], parentCalls=trials[0][1]['seeCalls'],
            lazyCalls=trials[1][1]['seeCalls'],
            parentSeconds=statistics.median(r['seconds'] for a,r,_ in trials if a=='parent'),
            lazySeconds=statistics.median(r['seconds'] for a,r,_ in trials if a=='lazy')))
        save(out/'full-completion.json', full)
        for arm, fn in [('parent',original),('lazy',candidate)]:
            for seconds in plan['deadlinesSeconds']:
                result,_ = invoke(case,fn,seconds=seconds)
                result.pop('samples')
                timed.append(dict(id=case['id'],split=case['split'],arm=arm,budgetSeconds=seconds,**result))
        save(out/'deadline-results.json', timed)
    # Branch/cancellation contracts use development inputs only. They do not
    # change the real profile or enter the held-out cost comparison.
    for case in [c for c in cases if c['split']=='development']:
        for limit in (1,2,5,25):
            for arm,fn in [('parent',original),('lazy',candidate)]:
                r,_=invoke(case,fn,interrupt=limit)
                assert not r['completed'] and r['move']==case['move']
                cancelled.append(dict(id=case['id'],arm=arm,atCheck=limit,passed=True))
        a,ac=invoke(case,original,king_only=True);b,bc=invoke(case,candidate,king_only=True)
        assert a['completed'] and b['completed'] and a['move']==b['move'] and not ac and not bc
    save(out/'cancellation.json',cancelled)
    assert engine_module.EngineV2._commit_material_check is original
    validation=[r for r in full if r['split']=='held-out']
    parent_calls=sum(r['parentCalls'] for r in validation);lazy_calls=sum(r['lazyCalls'] for r in validation)
    assert parent_calls>0
    ratio=lazy_calls/parent_calls
    wall_ratio=sum(r['lazySeconds'] for r in validation)/sum(r['parentSeconds'] for r in validation)
    paired={(r['id'],r['budgetSeconds']):{} for r in timed if r['split']=='held-out'}
    for r in timed:
        if r['split']=='held-out':paired[(r['id'],r['budgetSeconds'])][r['arm']]=r
    rescued=sum(not v['parent']['completed'] and v['lazy']['completed'] for v in paired.values())
    regressed=sum(v['parent']['completed'] and not v['lazy']['completed'] for v in paired.values())
    return dict(passed=ratio<=.75 and wall_ratio<=1.05 and rescued>=1,
        integrityPassed=True, fullCompletionParityCases=len(full), heldOutCases=len(validation),
        parentSeeCalls=parent_calls,lazySeeCalls=lazy_calls,seeCallRatio=ratio,elapsedRatio=wall_ratio,
        deadlinePairs=len(paired),extraCompletedChecks=rescued,fewerCompletedChecks=regressed,
        cancellationChecks=len(cancelled),kingOnlyParityCases=2, defaultEngineUnchanged=True,
        privateSha256=seal['privateSha256'],newGames=0,strengthEvidence=False,
        limitations='Fixed recorded-root guard microbenchmark, not original 1000-world guard or game replay. '
        'Single machine deadline results are diagnostic; fewer checks or completion gains do not establish better moves.')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=('export','compare'));a=p.parse_args();plan=read(a.plan);out=ROOT/plan['output']
    if a.stage:
        result=export(plan,out) if a.stage=='export' else compare(plan,out)
        save(out/('export-result.json' if a.stage=='export' else 'gate.json'),result)
        return
    with locked_job(a.plan) as job:
        for stage in ('export','compare'):
            job.run(stage,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--stage',stage],plan['processSeconds'])
        gate=read(out/'gate.json')
        job.record(mechanismGatePassed=gate['passed'])


if __name__=='__main__':main()
