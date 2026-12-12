"""Isolated continuation-evidence diagnostic, with sealed private inference.

This does not modify a bot. Export reads only logged private inputs/own moves
and retained roots; inference receives no replay path or actual board. A later
process opens referee truth solely to audit already-sealed exclusions.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def continued(board):
    """Necessary king-only condition after a DELIVERED next observation.

Check the previous mover's king, not the side-to-move's king. Do not infer
orthodox check legality, repetition, move limits, or any opponent intention.
"""
    king = board.king(not board.turn)
    return king is not None and not board.is_attacked_by(board.turn, king)


def native_advance(enum, end):
    enum.advance(end)
    assert enum.native.finished(), 'Incomplete diagnostic enumeration; no retry'
    assert not enum.last_was_downsampled, 'Unexpected support truncation'
    return set(enum.iter_positions())


def fixture():
    import chess
    from referee import FowBoard, fow_moves, observation, outcome
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    rows = []
    for index, side in enumerate([chess.WHITE, chess.BLACK]):
        boards = [FowBoard(f) for f in
                  ['r6k/8/8/8/8/8/8/K7 w - - 0 1',
                   '1r5k/8/8/8/8/8/8/K7 w - - 0 1']]
        move = chess.Move.from_uci('a1b1')
        if side == chess.BLACK:
            boards = [FowBoard(b.mirror().fen(en_passant='xfen')) for b in boards]
            move = chess.Move(chess.square_mirror(move.from_square),
                              chess.square_mirror(move.to_square))
        prior = [observation(b, side) for b in boards]
        assert prior[0] == prior[1]
        assert all(move in fow_moves(b) for b in boards)
        # The opponent has just attacked our king in one possible world. We
        # still get our turn; a wrongly oriented "no check" filter would fail.
        assert all(continued(b) for b in boards)
        assert boards[0].is_attacked_by(not side, boards[0].king(side))
        enum = LedgerEnumerator(side, 1980001+index,
                                initial_fens=[b.fen(en_passant='xfen') for b in boards])
        native_advance(enum, time.monotonic()+2.)
        history = PrivateHistory(side); history.accept(prior[0])
        for board in boards: board.push(move)
        post = [observation(b, side) for b in boards]
        assert post[0] == post[1]
        assert outcome(boards[0], Counter()) is None
        assert outcome(boards[1], Counter())[1] == 'King capturable'
        enum.update_own_move(move, history.accept(post[0]))
        retained = native_advance(enum, time.monotonic()+2.)
        safe = boards[0].fen(en_passant='xfen')
        unsafe = boards[1].fen(en_passant='xfen')
        assert safe in retained and retained <= {safe, unsafe}
        filtered = {f for f in retained if continued(FowBoard(f))}
        assert filtered == {safe}
        rows.append(dict(color='white' if side else 'black', ownMove=move.uci(),
            initialObservation=prior[0], deliveredObservation=post[0],
            unsafeLegalMovePreserved=True, newlyAttackedCurrentKingPreserved=True,
            baseline=sorted(retained), filtered=sorted(filtered),
            missingConditionReproduced=unsafe in retained))
    return dict(passed=True, cases=rows,
        mechanismReproduced=all(r['missingConditionReproduced'] for r in rows),
        strengthEvidence=False)


def export(plan, out):
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    manifest = []
    for index, case in enumerate(plan['cases']):
        wire, own = private_fixture(ROOT/case['replay'], case['color'])
        rows = {r['ply']: r for r in map(json.loads, (ROOT/case['metrics']).read_text().splitlines())}
        queries = []
        for q in case['queries']:
            ply, origin = q['ply'], q['rootPly']; row, old = rows[ply], rows[origin]
            assert row['enumerationComplete'] and old['enumerationComplete']
            assert row['currentWorlds'] == q['expectedPreWorlds']
            assert len(old['roots']) == len(set(old['roots'])) == old['currentWorlds']
            assert origin in (ply, ply-2) and own[ply] == row['move']
            query = dict(ply=ply, rootPly=origin, expectedPreWorlds=row['currentWorlds'],
                         roots=old['roots'], recordedCurrentRoots=row['roots'],
                         currentMove=own[ply], reconstructionMove=own[origin],
                         censored=ply+1 not in wire)
            query['observations'] = [wire[p] for p in range(min(ply+1, max(wire))+1)]
            queries.append(query)
        value = dict(id=case['id'], color=case['color'], seed=1980101+index,
                     queries=queries, privateInputsOnly=True)
        path = out/(case['id']+'.json'); save(path, value)
        manifest.append(dict(id=case['id'], sha256=sha(path), queries=len(queries)))
    return dict(passed=True, cases=manifest, strengthEvidence=False)


def infer(features, out, seconds):
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_fallback_knowledge.support_audit import reconstruct
    start = time.monotonic(); end = start+seconds
    side = features['color'] == 'white'; sealed = []
    for q in features['queries']:
        assert time.monotonic() < end
        if q['censored']:
            sealed.append(dict(ply=q['ply'], censored=True)); continue
        ply, origin, obs = q['ply'], q['rootPly'], q['observations']
        history = PrivateHistory(side)
        parsed = [history.accept(text) for text in obs]
        enum = LedgerEnumerator(side, features['seed'], initial_fens=q['roots'])
        native_advance(enum, end)
        if origin == ply:
            worlds = {f: FowBoard(f) for f in q['roots']}
        else:
            worlds, _ = reconstruct(q['roots'], q['reconstructionMove'],
                                    obs[origin:ply+1], side, end)
            enum.update_own_move(chess.Move.from_uci(q['reconstructionMove']), parsed[origin+1])
            enum.update_opp_move(parsed[origin+2])
        native_pre = native_advance(enum, end)
        assert native_pre == set(worlds), 'Python/native predecessor mismatch'
        assert len(worlds) == q['expectedPreWorlds']
        assert set(q['recordedCurrentRoots']) <= set(worlds)
        actions = None; baseline = set(); move = chess.Move.from_uci(q['currentMove'])
        for b in worlds.values():
            assert b.turn == side and observation(b, side) == obs[ply]
            legal = sorted(m.uci() for m in fow_moves(b))
            if actions is None: actions = legal
            assert legal == actions and move.uci() in legal
            after = b.copy(stack=False); after.push(move)
            if observation(after, side) == obs[ply+1]:
                baseline.add(after.fen(en_passant='xfen'))
        enum.update_own_move(move, parsed[ply+1])
        native_post = native_advance(enum, end)
        assert native_post == baseline, 'Python/native observation-only endpoint mismatch'
        filtered = {f for f in baseline if continued(FowBoard(f))}
        dropped = baseline-filtered
        sealed.append(dict(ply=ply, censored=False, preWorlds=len(worlds),
            ownMove=move.uci(), legalActions=actions, baseline=sorted(baseline),
            filtered=sorted(filtered), dropped=sorted(dropped),
            nativeObservationOnlyMatched=True, legalActionsUnchanged=True))
    # This file is sealed before the audit process is permitted to read truth.
    result = dict(id=features['id'], color=features['color'], queries=sealed,
        seconds=time.monotonic()-start, passed=True, strengthEvidence=False)
    save(out/'private-inference.json', result)
    return dict(passed=True, id=features['id'], queries=len(sealed),
        inferenceSha256=sha(out/'private-inference.json'), seconds=result['seconds'],
        strengthEvidence=False)


def audit(plan, out):
    from referee import FowBoard, observation, outcome
    root = out.parent
    totals = Counter(); by_color = {c: Counter() for c in ['white', 'black']}
    examples = []; seals = {}
    for case in plan['cases']:
        path = root/case['id']/'private-inference.json'
        seals[case['id']] = sha(path)
        inferred = json.loads(path.read_text())
        features = json.loads((root/'export'/(case['id']+'.json')).read_text())
        assert inferred['id'] == case['id'] and inferred['passed']
        replay = json.loads((ROOT/case['replay']).read_text())
        wanted = {q['ply']+1 for q in inferred['queries'] if not q['censored']}
        actual = FowBoard(); truth = {}
        for frame in replay['frames']:
            if frame['ply']: actual.push_uci(frame['move'])
            if frame['ply'] in wanted: truth[frame['ply']] = actual.copy(stack=False)
        color = case['color']; side = color == 'white'
        totals['sourceGroups'] += 1
        for q, f in zip(inferred['queries'], features['queries'], strict=True):
            assert q['ply'] == f['ply']
            totals['queries'] += 1
            if q['censored']:
                totals['censored'] += 1; continue
            baseline, filtered, dropped = map(set, [q['baseline'], q['filtered'], q['dropped']])
            assert filtered <= baseline and dropped == baseline-filtered
            true = truth[q['ply']+1]
            assert observation(true, side) == f['observations'][-1]
            assert outcome(true, Counter()) is None
            for fen in dropped:
                terminal = outcome(FowBoard(fen), Counter())
                assert terminal and terminal[1] == 'King capturable', 'False exclusion'
            present = true.fen(en_passant='xfen') in baseline
            if present: assert true.fen(en_passant='xfen') in filtered
            placement = true.board_fen()
            placement_present = placement in {FowBoard(b).board_fen() for b in baseline}
            if placement_present: assert placement in {FowBoard(b).board_fen() for b in filtered}
            for counter in [totals, by_color[color]]:
                counter['observedQueries'] += 1; counter['baselineWorlds'] += len(baseline)
                counter['droppedWorlds'] += len(dropped); counter['affectedQueries'] += bool(dropped)
                counter['emptyFilteredSupports'] += not bool(filtered)
                counter['actualFullFenPresent'] += present
                counter['actualPlacementPresent'] += placement_present
            if dropped:
                examples.append(dict(id=case['id'], ply=q['ply'], baseline=len(baseline),
                    dropped=len(dropped), exampleDropped=sorted(dropped)[0],
                    actualFullFenPresent=present, actualPlacementPresent=placement_present))
    rule = plan['mechanismGate']
    fixture_result = json.loads((root/'fixture/result.json').read_text())
    checks = dict(structuralReproduction=fixture_result['mechanismReproduced'],
        allGroups=totals['sourceGroups'] == len(plan['cases']),
        minimumAuditableTruth=totals['actualFullFenPresent'] >= rule['minimumActualPresentQueries'],
        minimumAffected=totals['affectedQueries'] >= rule['minimumAffectedQueries'],
        bothColorsAffected=all(c['affectedQueries'] >= 1 for c in by_color.values()),
        zeroFalseExclusions=True)
    assert all(sha(root/k/'private-inference.json') == v for k,v in seals.items())
    return dict(passed=True, mechanismPassed=all(checks.values()), checks=checks,
        totals=dict(totals), byColor={k:dict(v) for k,v in by_color.items()},
        examples=examples, sealedInferenceHashes=seals,
        note='One-step conservative filter only; no calibrated likelihood, bot integration, or strength result.',
        strengthEvidence=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--stage', choices=['fixture','export','infer','audit'])
    parser.add_argument('--features', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--seconds', type=float, default=60.)
    args = parser.parse_args()
    if args.stage:
        if args.stage == 'infer':
            result = infer(json.loads(args.features.read_text()), args.output, args.seconds)
        elif args.stage == 'fixture': result = fixture()
        else:
            plan = json.loads(args.plan.read_text())
            result = export(plan, args.output) if args.stage == 'export' else audit(plan, args.output)
        save(args.output/'result.json', result)
        print(json.dumps(result), flush=True)
        return
    with locked_job(args.plan) as job:
        base = [job.runtime['pythonPath'], __file__]
        for stage in ['fixture','export']:
            job.run(stage, [*base, '--plan', args.plan.resolve(), '--stage', stage,
                           '--output', job.out/stage], 60)
        for case in job.plan['cases']:
            job.run(case['id'], [*base, '--stage', 'infer', '--features',
                job.out/'export'/(case['id']+'.json'), '--output', job.out/case['id'],
                '--seconds', job.plan['caseSeconds']], job.plan['caseSeconds']+5)
        job.run('audit', [*base, '--plan', args.plan.resolve(), '--stage', 'audit',
                         '--output', job.out/'audit'], 60)
        result = json.loads((job.out/'audit/result.json').read_text())
        save(job.out/'gate.json', result)
        save(job.out/'completion-audit.json', dict(passed=True,
            sourcePins=len(job.plan['hashes']), processes=len(job.state['attempts']),
            peakRssBytes=max(a['peakRssBytes'] for a in job.state['attempts']),
            failures=0, completedAt=datetime.now(timezone.utc).isoformat(),
            strengthEvidence=False))


if __name__ == '__main__': main()
