"""Locked cancellation telemetry contracts and private development decisions.

No source overlay, native build, new policy, full game, or strength selection.
All full-turn probes use the unchanged lazy-material candidate; the sole
comparison is observing versus not observing its existing exceptions.
"""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_search_stop.observe import observe_budget_errors


def read(path):
    return json.loads(Path(path).read_text())


def contracts():
    class Cancel(RuntimeError):
        pass
    runtime = SimpleNamespace(BudgetExpired=Cancel, CURRENT=SimpleNamespace(
        phase='search', solution=SimpleNamespace(total_tree_nodes=17, iterations=8)))
    original = Cancel.__init__
    with observe_budget_errors(runtime) as records:
        try:
            with observe_budget_errors(runtime):
                pass
        except RuntimeError as exc:
            assert str(exc) == 'Nested cancellation observer'
        else:
            raise AssertionError('Nested observer accepted')
        try:
            raise Cancel('bounded tree capacity')
        except Cancel as exc:
            assert type(exc) is Cancel and exc.args == ('bounded tree capacity',)
        assert records == [dict(reason='bounded tree capacity', phase='search',
                                savedNodes=17, savedIterations=8)]
    assert Cancel.__init__ is original and '__init__' not in Cancel.__dict__
    try:
        with observe_budget_errors(runtime):
            raise ValueError('unrelated')
    except ValueError as exc:
        assert str(exc) == 'unrelated'
    assert Cancel.__init__ is original
    class Custom(RuntimeError):
        def __init__(self, text, *, prefix):
            super().__init__(prefix+text)
    own_init = Custom.__dict__['__init__']
    runtime.BudgetExpired = Custom
    runtime.CURRENT = None
    with observe_budget_errors(runtime) as records:
        exc = Custom('test', prefix='prefix:')
        assert str(exc) == 'prefix:test' and records[0]['phase'] is None
    assert Custom.__dict__['__init__'] is own_init
    return dict(passed=True, nestedRejected=True, identityAndArgumentsPreserved=True,
                inheritedAndExplicitInitRestored=True, unrelatedExceptionPreserved=True)


def extract(plan, out):
    folder = out/'private'; folder.mkdir()
    seals = {}
    for index, case in enumerate(plan['cases']):
        replay = read(ROOT/case['replay'])
        rows = [json.loads(line) for line in (ROOT/case['trace']).read_text().splitlines() if line.strip()]
        row = next(r for r in rows if r['ply'] == case['ply'])
        observations = {}; moves = {}
        for event in replay['protocol']['events']:
            if event['side'] != case['color'] or event['ply'] > case['ply']:
                continue
            text = event['text']; ply = event['ply']
            if event['direction'] == 'input' and len(text) == 64 and not set(text)-set('?-PNBRQKpnbrqk'):
                assert ply not in observations
                observations[ply] = text
            elif event['direction'] == 'output' and text.startswith('move ') and ply < case['ply']:
                assert str(ply) not in moves
                moves[str(ply)] = text.split()[1]
        value = dict(observations=[observations[i] for i in range(case['ply']+1)],
            ownMoves=moves, originSnapshot=row['snapshot'], roots=row['roots'],
            color=case['color'], ply=case['ply'])
        assert value['roots'] and len(value['roots']) <= 32
        path = folder/f'{index}.json'; save(path, value); seals[str(index)] = sha(path)
    save(out/'private-manifest.json', seals)


def decision(plan, arm, seed, index, out):
    manifest = read(ROOT/plan['manifest'])
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(manifest['stockfish'], enabled=True)
    import chess
    import fow_bounded as runtime
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_idle_budget.policy import IdleBudgetEnumerator
    from benchmarks.misty_lazy_material.policy import Controller
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_hidden_captor.integration import portable_read
    if index is None:
        feature = read(ROOT/plan['parityCase']); side = False
    else:
        path = ROOT/plan['output']/'private'/f'{index}.json'
        assert sha(path) == read(ROOT/plan['output']/'private-manifest.json')[str(index)]
        feature = read(path)
        assert set(feature) == {'observations','ownMoves','originSnapshot','roots','color','ply'}
        side = feature['color'] == 'white'
    controller = Controller(side, seed, lazy_material=True)
    engine = controller.strategy._engine
    original_init = runtime.BudgetExpired.__init__
    try:
        if index is None:
            for event in feature['events'][:4]:
                if event['kind'] == 'own': controller.own = chess.Move.from_uci(event['ownMove'])
                controller.accept([event['observation']])
            controller.enum.advance(time.monotonic()+10.)
            assert controller.enum.native.finished() and controller.enum.size > 32
            iterations = 8
        else:
            for ply, text in enumerate(feature['observations']):
                if str(ply-1) in feature['ownMoves']:
                    controller.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                controller.accept([text])
            assert controller.enum.digest == feature['originSnapshot']['digest']
            legal = sorted(m.uci() for m in controller.history.legal_moves())
            for fen in feature['roots']:
                board = FowBoard(fen)
                assert board.turn == side and observation(board, side) == controller.history.current
                assert sorted(m.uci() for m in fow_moves(board)) == legal
            controller.enum = IdleBudgetEnumerator(side, seed, initial_fens=feature['roots'])
            engine.enumerator = controller.enum
            controller.enum.advance(time.monotonic()+.1)
            assert controller.enum.native.finished() and controller.enum.size == len(feature['roots'])
            iterations = None
        before = dict(snapshot=controller.enum.snapshot.__dict__, rng=repr(engine.rng.getstate()))
        observer = observe_budget_errors(runtime) if arm == 'observed' else nullcontext([])
        with observer as records, patch.object(Path, 'read_text', portable_read):
            move, row = controller.play([], 180., 2., iterations)
        assert runtime.BudgetExpired.__init__ is original_init
        save(out/'decision.json', row); save(out/'cancellations.json', records)
        audit_decision(row, controller.history.current, 'white' if side else 'black'); audit_idle(row)
        assert row['source'] in ('search','search_checkpoint') and move in controller.history.legal_moves()
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['snapshot'] == before['snapshot'] and row['kingGuard']['completed']
        assert row['uci']['hardKills'] == engine._stockfish.fallback_count == engine._stockfish.restart_count == 0
        assert row['lazyMaterial']['enabled'] and row['treeNodes'] <= 8192
        assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
        if index is None:
            assert row['iterations'] == 8 and not row['searchInterrupted'] and not records
        elif arm == 'observed' and row['searchInterrupted']:
            assert any(r['phase'] == 'search' for r in records), 'Missed swallowed cancellation'
        sol = engine.last_solution
        fingerprint = dict(move=row['move'], roots=row['roots'],
            policy={m.uci():p for m,p in sol.strategy_at_root.items()},
            values={m.uci():v for m,v in sol.action_values_at_root.items()},
            iterations=row['iterations'], treeNodes=row['treeNodes'], rng=repr(engine.rng.getstate()),
            riskCounts=row['kingGuard']['counts'], endpoint=row['endpoint'], digest=row['digest'])
        return dict(passed=True, arm=arm, seed=seed, case=index, before=before,
            fingerprint=fingerprint, cancellations=records, seconds=row['decisionSeconds'],
            searchInterrupted=row['searchInterrupted'], relativeEndpointOnly=index is not None,
            strengthEvidence=False, newGames=0)
    finally:
        controller.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--mode', choices=('contracts','decision'))
    parser.add_argument('--arm', choices=('unobserved','observed'))
    parser.add_argument('--seed', type=int); parser.add_argument('--index', type=int)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    if args.mode:
        result = contracts() if args.mode == 'contracts' else decision(plan,args.arm,args.seed,args.index,args.output)
        save(args.output/'result.json',result); return
    with locked_job(args.plan) as job:
        # This job may wait for the live screen, but cannot silently follow a
        # failed predecessor. The complete outcome never filters its launch.
        previous = read(ROOT/plan['predecessor']/'progress.json')
        summary = read(ROOT/plan['predecessor']/'screen-summary.json')
        assert previous['status'] == 'completed'
        assert summary['completedGames'] == 24 and not summary['partial']
        assert summary['technicalFailures'] == summary['forfeits'] == 0 and summary['cleanAudits']
        extract(plan, job.out)
        def run(label, mode, *extra):
            folder = job.out/label
            job.run(label,[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),
                '--mode',mode,'--output',folder,*extra],plan['processSeconds'])
            return read(folder/'result.json')
        run('contracts','contracts'); results=[]
        for seed in plan['paritySeeds']:
            pair=[run(f'parity-{seed}-{arm}','decision','--arm',arm,'--seed',seed)
                  for arm in ('unobserved','observed')]
            assert pair[0]['before'] == pair[1]['before']
            assert pair[0]['fingerprint'] == pair[1]['fingerprint']
            results.extend(pair)
        for index,case in enumerate(plan['cases']):
            for repeat,seed in enumerate(case['seeds']):
                order=('unobserved','observed') if repeat == 0 else ('observed','unobserved')
                pair=[run(f'case-{index}-{seed}-{arm}','decision','--index',index,'--arm',arm,'--seed',seed) for arm in order]
                assert pair[0]['before'] == pair[1]['before']
                assert pair[0]['fingerprint']['roots'] == pair[1]['fingerprint']['roots']
                results.extend(pair)
        reasons=[c['reason'] for r in results if r['case'] is not None for c in r['cancellations'] if c['phase']=='search']
        save(job.out/'gate.json',dict(passed=True,processes=len(job.state['attempts']),
            results=results, searchCancellationReasons=reasons,
            capacityStopReproduced='bounded tree capacity' in reasons,
            evidence='Telemetry validity and development mechanisms only; not exact original timed-state reproduction',
            sourcePins=len(plan['hashes']), newGames=0, strengthEvidence=False,
            gamesAuthorized=False, defaultChanged=False))


if __name__ == '__main__':
    main()
