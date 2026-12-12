"""Sealed private-stream scan followed by a separate post-decision truth audit."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def prepare(plan, out):
    # This stage copies only the chosen player's wire and telemetry fields.
    # It cannot choose moves and never imports the new policy.
    fields = ('ply', 'move', 'endpoint', 'digest', 'snapshot', 'roots', 'currentWorlds',
              'enumerationComplete', 'truncated', 'droppedContinuations', 'budgetSeconds')
    cases = []
    for case in plan['cases']:
        replay = json.loads((ROOT/case['replay']).read_text())
        assert not replay.get('failedSide') and not replay['protocol'].get('truncated')
        wire, own = {}, {}
        for event in replay['protocol']['events']:
            if event['side'] != case['side']:
                continue
            text, ply = event['text'], event['ply']
            if event['direction'] == 'input' and len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
                assert str(ply) not in wire; wire[str(ply)] = text
            elif event['direction'] == 'output' and text.startswith('move '):
                assert str(ply) not in own; own[str(ply)] = text.split()[1]
        assert set(map(int, wire)) == set(range(max(map(int, wire))+1))
        rows = [json.loads(line) for line in (ROOT/case['metrics']).read_text().splitlines()]
        assert len(rows) == len(own)
        cases.append(dict(id=case['id'], side=case['side'], wire=wire, own=own,
                          rows=[{key:row[key] for key in fields} for row in rows]))
    save(out/'private-streams.json', cases)
    save(out/'private-seal.json', dict(sha256=sha(out/'private-streams.json'), cases=len(cases),
                                     fields=list(fields), refereeBoardsIncluded=False))


def scan(plan, out):
    import chess
    from fow_chess.p_enum.enumerator import _obs_piece_bitmasks
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_checkpoint_replay.recovery import extend_digest
    from benchmarks.misty_forcing_proof.search import find_attack
    assert sha(out/'private-streams.json') == json.loads((out/'private-seal.json').read_text())['sha256']
    fixture = json.loads((ROOT/plan['developmentFixture']).read_text())
    context = dict(fixture['input']); context.pop('move')
    history_board = __import__('referee').FowBoard(context['roots'][0])
    moves = [m.uci() for m in __import__('referee').fow_moves(history_board)]
    original = fixture['originalMove']
    assert find_attack(original, moves, context)['status'] == 'disabled'
    cancelled = find_attack(original, moves, context, enabled=True, seconds=0.)
    assert cancelled['move'] == original and not cancelled['certificate']
    development = find_attack(original, moves, context, enabled=True, seconds=plan['caseSeconds'])
    save(out/'scanner-contracts.json', dict(disabledPassed=True, cancellationPassed=True,
                                         development=development, heldOut=False))
    assert development['status'] == 'proved' and development['changed']
    results, skipped = [], Counter()
    for case in json.loads((out/'private-streams.json').read_text()):
        side = case['side'] == 'white'; history = PrivateHistory(side)
        digest = hashlib.sha256(b'uci-misty-v5').hexdigest()
        rows = {row['ply']:row for row in case['rows']}
        tainted = False
        for ply in range(max(map(int, case['wire']))+1):
            obs = history.accept(case['wire'][str(ply)])
            if ply:
                move = chess.Move.from_uci(case['own'][str(ply-1)]) if (ply % 2 == 1) == side else None
                white, black = _obs_piece_bitmasks(obs)
                event = (move is not None, (move.from_square, move.to_square, move.promotion or 0) if move else (0,0,0),
                         int(obs.visibility_mask), [*white,*black],
                         -1 if obs.own_capture_square is None else int(obs.own_capture_square),
                         -1 if obs.opp_capture_landing_square is None else int(obs.opp_capture_landing_square))
                digest = extend_digest(digest, event)
            if ply not in rows:
                continue
            row = rows[ply]
            assert row['endpoint'] == ply and row['digest'] == digest
            assert row['move'] == case['own'][str(ply)]
            tainted |= bool(row['truncated'] or row['droppedContinuations'])
            n = row['currentWorlds']
            if tainted or not row['enumerationComplete'] or not 0 < n <= plan['maxWorlds']:
                skipped['incomplete, inherited truncation, or size outside limit'] += 1
                continue
            assert row['snapshot']['coverage'] == 'exact' and row['snapshot']['size'] == n
            assert len(row['roots']) == len(set(row['roots'])) == n
            legal = [m.uci() for m in history.legal_moves()]
            context = dict(roots=row['roots'], private_observation=case['wire'][str(ply)], side=side,
                           snapshot=row['snapshot'], endpoint=ply, digest=digest,
                           generation=row['snapshot']['generation'], inherited_truncation=tainted,
                           dropped_continuations=row['droppedContinuations'])
            allowance = min(plan['caseSeconds'], plan['turnBudgetFraction']*row['budgetSeconds'])
            choice = find_attack(row['move'], legal, context, enabled=True, seconds=allowance,
                                 max_nodes=plan['maxNodes'])
            assert choice['move'] in legal
            assert choice['seconds'] <= allowance+plan['elapsedSlackSeconds']
            results.append(dict(case=case['id'], ply=ply, context=context, legal=legal,
                                allowanceSeconds=allowance, choice=choice))
        save(out/'scan-progress.json', dict(completedCase=case['id'], decisions=len(results), skipped=dict(skipped)))
    save(out/'selections.json', results)
    save(out/'selection-seal.json', dict(sha256=sha(out/'selections.json'), eligible=len(results),
                                       skipped=dict(skipped), cases=len(plan['cases']), refereeTruthUsed=False))


def oracle(board, action, side, counts):
    """Separate exhaustive traversal, also allowing a quiet baseline action.

    For private worlds, repetition counts are optimistic (no earlier repeats).
    Finding an escape is still valid evidence against a forced win: an omitted
    repetition draw would also escape. This does not prove a quiet action wins.
    """
    import chess
    from referee import fow_moves, outcome, position_key
    win = '1-0' if side else '0-1'
    action = chess.Move.from_uci(action)
    if action not in fow_moves(board):
        return dict(forced=False, reason='illegal', reply=None)
    child = board.copy(stack=False); child.push(action)
    counts = counts.copy(); counts[position_key(child)] += 1
    terminal = outcome(child, counts)
    if terminal:
        return dict(forced=terminal[0] == win, reason=terminal[1], reply=None)
    replies = list(fow_moves(child))
    assert replies
    for reply in replies:
        nxt = child.copy(stack=False); nxt.push(reply)
        repetitions = counts.copy(); repetitions[position_key(nxt)] += 1
        terminal = outcome(nxt, repetitions)
        if terminal is None or terminal[0] != win:
            return dict(forced=False, reason='escaping reply', reply=reply.uci())
    return dict(forced=True, reason='all replies lose', reply=None, replies=len(replies))


def post_audit(plan, out):
    import chess
    from referee import FowBoard, fow_moves, position_key
    seal = json.loads((out/'selection-seal.json').read_text())
    assert sha(out/'selections.json') == seal['sha256']
    rows = json.loads((out/'selections.json').read_text())
    certified = [row for row in rows if row['choice']['certificate']]
    cases = {case['id']:case for case in plan['cases']}
    audits = []
    for case_id in cases:
        selected = [row for row in certified if row['case'] == case_id]
        if not selected:
            continue
        replay = json.loads((ROOT/cases[case_id]['replay']).read_text())
        board = FowBoard(); counts = Counter({position_key(board):1})
        targets = {row['ply']:row for row in selected}
        for ply, frame in enumerate(replay['frames']):
            if ply:
                move = chess.Move.from_uci(frame['move']); assert move in fow_moves(board)
                board.push(move); counts[position_key(board)] += 1
            if ply not in targets:
                continue
            row = targets[ply]; context = row['context']; choice = row['choice']; side = context['side']
            assert board.turn == side and frame[cases[case_id]['side']] == context['private_observation']
            private = [FowBoard(fen) for fen in context['roots']]
            assert any(position_key(b) == position_key(board) for b in private), 'Certified support omitted actual board'
            assert all(oracle(b, choice['move'], side, Counter({position_key(b):1}))['forced'] for b in private)
            actual = oracle(board, choice['move'], side, counts)
            assert actual['forced'], 'Post-decision truth refuted a certificate'
            baseline = [oracle(b, choice['original'], side, Counter({position_key(b):1})) for b in private]
            missed = choice['changed'] and any(not result['forced'] for result in baseline)
            audits.append(dict(case=case_id, ply=ply, original=choice['original'], move=choice['move'],
                               worlds=len(private), actual=actual, baseline=baseline,
                               missedProof=missed, truthUsedOnlyAfterSeal=True))
    assert len(audits) == len(certified)
    missed = [a for a in audits if a['missedProof']]
    passed = len({a['case'] for a in missed}) >= plan['minimumMissedGames']
    assert sha(out/'selections.json') == seal['sha256']
    save(out/'audit.json', dict(integrityPassed=True, usefulnessGatePassed=passed, eligibleDecisions=len(rows),
        totalDecisions=len(rows)+sum(seal['skipped'].values()), skipped=seal['skipped'], cases=len(cases),
        certificates=len(audits), changedCertificates=sum(row['choice']['changed'] for row in certified),
        missedProofs=len(missed), missedGames=len({a['case'] for a in missed}), audits=audits,
        maxScanSeconds=max((r['choice']['seconds'] for r in rows), default=0.),
        meanScanSeconds=sum(r['choice']['seconds'] for r in rows)/len(rows) if rows else 0.,
        incompleteScans=sum(r['choice']['status']=='incomplete' for r in rows),
        newGames=0, strengthEvidence=False, controllerInstalled=False, defaultChanged=False,
        limitations='Historical private-stream mechanism test on Mac; no new games, equal-budget whole-turn integration, Linux timing calibration or proof of strength. Exact support provenance is inherited from the frozen native ledger.'))


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=['prepare','scan','audit']); args = parser.parse_args()
    plan = json.loads(args.plan.read_text()); out = ROOT/plan['output']
    if args.stage:
        {'prepare':prepare,'scan':scan,'audit':post_audit}[args.stage](plan, out)
        return
    with locked_job(args.plan) as job:
        for stage in ('prepare','scan','audit'):
            job.run(stage, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(), '--stage', stage], plan[stage+'Seconds'])


if __name__ == '__main__':
    main()
