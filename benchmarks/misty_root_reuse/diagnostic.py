"""Fixed-work private-history mechanism study, not a strength evaluation."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path): return json.loads(Path(path).read_text())


def prepare(plan, out):
    private = out/'private'; private.mkdir()
    cases = []; skipped = []
    for stream in plan['streams']:
        rows = [json.loads(s) for s in (ROOT/stream['metrics']).read_text().splitlines()]
        def eligible(row):
            return (row['ply'] >= plan['minimumPly'] and row['source'] == 'search'
                    and not row['error'] and len(set(row['roots'])) == 32)
        pairs = [(a, b) for a, b in zip(rows, rows[1:])
                 if eligible(a) and eligible(b) and b['ply'] == a['ply']+2]
        if not pairs:
            skipped.append(stream['id']); continue
        a, b = pairs[0]; wire = {}; own = {}
        for e in read(ROOT/stream['replay'])['protocol']['events']:
            if e['side'] != stream['side'] or e['ply'] > b['ply']: continue
            if e['direction'] == 'input' and len(e['text']) == 64 and set(e['text']) <= set('?-PNBRQKpnbrqk'):
                assert e['ply'] not in wire; wire[e['ply']] = e['text']
            elif e['direction'] == 'output' and e['text'].startswith('move ') and e['ply'] < b['ply']:
                assert str(e['ply']) not in own; own[str(e['ply'])] = e['text'].split()[1]
        assert set(wire) == set(range(b['ply']+1))
        assert own[str(a['ply'])] == a['move']
        feature = dict(id=stream['id'], side=stream['side'], privateInputsOnly=True,
            observations=[wire[p] for p in range(b['ply']+1)], ownMoves=own,
            turns=[{k:r[k] for k in ('ply', 'roots', 'digest', 'move')} for r in (a, b)])
        path = private/(stream['id']+'.json'); save(path, feature); cases.append(str(path.relative_to(ROOT)))
    save(out/'probe-plan.json', dict(plan, cases=cases))
    save(out/'private-seal.json', dict(cases=cases, skipped=skipped,
        hashes={p:sha(ROOT/p) for p in cases}, refereeTruthUsed=False, outcomeFiltered=False))


def contracts(out):
    from dataclasses import replace
    import random
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_root_reuse.policy import Forecast, Path as ForecastPath, compatible, mix, ExportExpired
    board = FowBoard(); side = True
    prefix = ((None, observation(board, side)),)
    root = board.fen(en_passant='xfen'); board.push_uci('e2e4'); own_view = observation(board, side)
    board.push_uci('e7e5'); next_view = observation(board, side); fen = board.fen(en_passant='xfen')
    path = ForecastPath(root, 'e7e5', fen, 1.)
    forecast = Forecast(prefix, 'e2e4', 64, (path,))
    events = [*prefix, ('e2e4', own_view), (None, next_view)]
    legal = tuple(sorted(m.uci() for m in fow_moves(board)))
    check = lambda: None
    weights, _ = compatible(forecast, events, side, legal, check)
    assert weights == {fen:1.}
    assert compatible(forecast, events+[events[-1]], side, legal, check)[0] == {}
    assert compatible(forecast, [*prefix, ('d2d4', own_view), (None, next_view)], side, legal, check)[0] == {}
    assert compatible(forecast, [(None, '?'*64), *events[1:]], side, legal, check)[0] == {}
    assert compatible(forecast, [*prefix, ('e2e4', '?'*64), (None, next_view)], side, legal, check)[0] == {}
    assert compatible(forecast, [*prefix, ('e2e4', own_view), (None, '?'*64)], side, legal, check)[0] == {}
    assert compatible(replace(forecast, paths=(replace(path, mass=0.),)), events, side, legal, check)[0] == {}
    caught = False
    try: compatible(forecast, events, side, (), check)
    except AssertionError: caught = True
    assert caught
    def cancel(): raise ExportExpired('injected')
    caught = False
    try: compatible(forecast, events, side, legal, cancel)
    except ExportExpired: caught = True
    assert caught
    fresh = [str(i) for i in range(32)]
    selected, carried = mix(fresh, {str(i):1. for i in range(8, 64)}, random.Random(917))
    assert len(selected) == len(set(selected)) == 32 and selected[:16] == fresh[:16]
    assert len(carried) == 16
    assert mix(fresh, {}, random.Random(1)) == (fresh, [])
    assert mix(fresh[:31], {'new':1.}, random.Random(1)) == (fresh[:31], [])
    # A cancelled export never publishes partial state: exception happens before
    # the controller's assignment, tested additionally in an actual solver below.
    save(out/'contracts.json', dict(passed=True, checks=['two-private-view lineage',
        'stale rejection', 'wrong action rejection', 'prefix rejection', 'both view rejections',
        'zero mass exclusion', 'legal action integrity', 'cancellation propagation',
        'sixteen fresh roots', 'no duplicates', 'empty and small support identity']))


def probe(plan, index, mode, interrupted, out):
    sys.path.insert(0, str(ROOT/plan['source']/'src'))
    import chess
    import fow_bounded as runtime
    import fow_rust.fow_rust as native
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_idle_budget.policy import Controller as Parent, IdleBudgetEnumerator
    from benchmarks.misty_root_reuse.policy import Controller
    from benchmarks.misty_hidden_captor.integration import portable_read
    manifest = read(ROOT/plan['manifest'])
    assert sha(native.__file__) == manifest['nativeModuleHashes'][str(Path(native.__file__).resolve())]
    configure(manifest['stockfish'], enabled=True)
    seal = read(ROOT/plan['output']/'private-seal.json')
    assert sha(ROOT/plan['cases'][index]) == seal['hashes'][plan['cases'][index]]
    feature = read(ROOT/plan['cases'][index]); side = feature['side'] == 'white'; seed = plan['seed']+index
    c = Parent(side, seed) if mode == 'parent' else Controller(side, seed,
        root_reuse=mode == 'reuse', observe_reuse=mode == 'observe')
    fingerprints = []; records = []; last = -1
    original_readout = runtime.checkpoint
    def stop_after_complete(solution):
        original_readout(solution)
        # Raise on the *next* checked native call, after the reuse wrapper has
        # copied a complete checkpoint. This exercises retained-policy recovery.
        if interrupted and solution.iterations >= 64:
            runtime.CURRENT.search_deadline = time.monotonic()-.001
    try:
        for t, turn in enumerate(feature['turns']):
            for ply in range(last+1, turn['ply']+1):
                if str(ply-1) in feature['ownMoves']:
                    c.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                c.accept([feature['observations'][ply]])
            last = turn['ply']
            if t == 0: assert c.enum.digest == turn['digest']
            legal = sorted(m.uci() for m in c.history.legal_moves())
            for fen in turn['roots']:
                b = FowBoard(fen)
                assert b.turn == side and observation(b, side) == c.history.current
                assert sorted(m.uci() for m in fow_moves(b)) == legal
            c.enum = IdleBudgetEnumerator(side, seed+t, initial_fens=turn['roots'])
            c.strategy._engine.enumerator = c.enum; c.enum.advance(time.monotonic()+.1)
            assert c.enum.native.finished() and c.enum.size == 32
            with patch.object(Path, 'read_text', portable_read), patch.object(runtime, 'checkpoint', stop_after_complete):
                move, row = c.play([], 180., 2., fixed_iterations=plan['iterations'])
            save(out/f'decision-{t}.json', row)
            assert row['source'] == 'search' and not row['error']
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert move.uci() in legal and len(row['roots']) == 32
            if interrupted: assert row['searchInterrupted'] and row['iterations'] == 64
            else: assert not row['searchInterrupted'] and row['iterations'] == plan['iterations']
            report = row.get('rootReuse', {})
            assert report.get('overheadSeconds', 0.) <= .035
            if report.get('applied'):
                assert row['roots'] == report['proposedRoots']
                assert row['roots'][:16] == report['freshRoots'][:16]
                for fen in report['carried']:
                    b = FowBoard(fen)
                    assert observation(b, side) == c.history.current
                    assert sorted(m.uci() for m in fow_moves(b)) == legal
            eng = c.strategy._engine; sol = eng.last_solution
            fp = {k:row[k] for k in ('move','roots','iterations','treeNodes','snapshot','commits')}
            fp.update(policy={m.uci():v for m,v in sol.strategy_at_root.items()},
                values=row['kingGuard']['values'], risks=row['kingGuard']['counts'],
                rng=repr(eng.rng.getstate()), prevValue=eng.gadget_blueprint._prev_value)
            fingerprints.append(fp)
            forecast = getattr(c, 'forecast', None)
            if forecast is not None: save(out/f'forecast-{t}.json', asdict(forecast))
            records.append(dict(ply=turn['ply'], move=move.uci(), recordedMove=turn['move'],
                applied=report.get('applied', False), carried=len(report.get('carried', [])),
                compatible=report.get('compatibleStates', 0), reason=report.get('reason'),
                captures=report.get('captures', []), captureStops=report.get('captureStops', []),
                forecastRetained=forecast is not None, overhead=report.get('overheadSeconds', 0.)))
        save(out/'fingerprint.json', fingerprints)
        save(out/'result.json', dict(passed=True, mode=mode, interrupted=interrupted,
            onPolicy=records[0]['move'] == records[0]['recordedMove'], turns=records,
            privateInputsOnly=True, strengthEvidence=False, newGames=0))
    finally:
        runtime.checkpoint = original_readout
        c.close()


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--index', type=int); p.add_argument('--mode'); p.add_argument('--interrupted', action='store_true')
    p.add_argument('--contracts', action='store_true'); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = read(a.plan)
    if a.contracts:
        sys.path.insert(0, str(ROOT/plan['source']/'src')); contracts(a.output); return
    if a.index is not None: probe(plan, a.index, a.mode, a.interrupted, a.output); return
    with locked_job(a.plan) as job:
        job.run('contracts', [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(),
            '--contracts', '--output', job.out/'contracts'], 30)
        prepare(plan, job.out); child = read(job.out/'probe-plan.json'); rows = []
        for i in range(len(child['cases'])):
            folders = {}
            for mode in ('parent', 'off', 'observe', 'reuse'):
                label = f'{i}-{mode}'
                folders[mode] = job.run(label, [job.runtime['pythonPath'], __file__, '--plan',
                    job.out/'probe-plan.json', '--index', i, '--mode', mode, '--output', job.out/label], plan['caseSeconds'])
            parent = read(folders['parent']/'fingerprint.json')
            for mode in ('off', 'observe'):
                assert parent == read(folders[mode]/'fingerprint.json'), mode+' changed baseline'
            assert parent[0] == read(folders['reuse']/'fingerprint.json')[0]
            result = read(folders['reuse']/'result.json')
            result['secondMoveChanged'] = parent[1]['move'] != result['turns'][1]['move']
            rows.append(dict(index=i, **result))
        cancelled = []
        if child['cases']:
            for mode in ('parent', 'observe'):
                label = 'cancel-'+mode
                folder = job.run(label, [job.runtime['pythonPath'], __file__, '--plan',
                    job.out/'probe-plan.json', '--index', 0, '--mode', mode, '--interrupted',
                    '--output', job.out/label], plan['caseSeconds'])
                cancelled.append(read(folder/'fingerprint.json'))
            assert cancelled[0] == cancelled[1], 'Read-only checkpoint capture changed interrupted policy'
        active = sum(r['turns'][1]['applied'] for r in rows)
        passed = len(rows) >= plan['minimumEligible'] and active >= plan['minimumApplied']
        save(job.out/'gate.json', dict(integrityPassed=True, mechanismPassed=passed,
            eligibleCases=len(rows), appliedCases=active, cases=rows, cancellationParityPassed=bool(cancelled),
            newGames=0, strengthEvidence=False,
            next='Pass permits a fresh whole-turn safety/availability protocol, never automatic strength games.',
            limitations='Fixed-work Mac parent with recorded32-root subsets and clamped historical own moves. This is neither Linux correctness-candidate strength nor a full-belief reconstruction.'))


if __name__ == '__main__': main()
