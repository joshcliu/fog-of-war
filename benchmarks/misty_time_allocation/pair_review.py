"""Explain a completed timing pair using sealed private roots, then postgame labels.

No engine, new game, resampling, alternative move choice or fitted parameter.
Every decision from both players is retained; selected examples are descriptive.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_time_allocation.mechanism_review import review as review_prefix


def read(path): return json.loads(Path(path).read_text())


def reply_info(board, uci, side):
    import chess
    from referee import fow_moves
    from benchmarks.misty_fallback_knowledge.support_audit import risk
    move = chess.Move.from_uci(uci); assert move in fow_moves(board)
    moving = board.piece_at(move.from_square); victim = board.piece_at(move.to_square)
    after = board.copy(stack=False); after.push(move)
    terminal = after.king(not side) is None or risk(board, uci, side)
    replies = [] if terminal else [r.uci() for r in fow_moves(after)
        if r.to_square == move.to_square and after.piece_at(r.to_square)
        and after.piece_at(r.to_square).color == side]
    return dict(moving=moving.symbol(), victim=victim.symbol() if victim else None,
                kingExposed=bool(risk(board, uci, side)), royalCapture=after.king(not side) is None,
                recaptureReplies=sorted(replies))


def extract(plan, out):
    from referee import FowBoard, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    prefix = review_prefix(plan); save(out/'prefix-audit.json', prefix)
    cohort = read(ROOT/plan['cohortProtocol']); root = ROOT/cohort['output']; rows = []
    assert {g['arm'] for g in prefix['gamesReviewed'] if g['stage'] == 'screen'} == {'conservative'}
    assert len([g for g in prefix['gamesReviewed'] if g['stage'] == 'screen']) == len(plan['games']) == 2
    for item in plan['games']:
        folder = root/'matches'/item['label']/'game'; game = read(folder/'summary.json')['games'][0]
        replay = read(folder/game['replay']); sides = [game['color'], 'white' if game['color'] == 'black' else 'black']
        wires = {s:{} for s in sides}
        for event in replay['protocol']['events']:
            text = event['text']
            if event['direction'] == 'input' and len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
                assert event['ply'] not in wires[event['side']]
                wires[event['side']][event['ply']] = text
        for role, side, suffix in zip(('candidate', 'parent'), sides, ('-metrics.jsonl', '-opponent-metrics.jsonl')):
            metrics = [json.loads(line) for line in (folder/f"{game['seed']}-{game['color']}{suffix}").read_text().splitlines()]
            history = PrivateHistory(side == 'white'); last = -1
            for m in metrics:
                while last < m['ply']:
                    last += 1; history.accept(wires[side][last])
                audit_decision(m, history.current, side)
                assert m['move'] in {move.uci() for move in history.legal_moves()}
                roots = []
                for fen in m['roots']:
                    board = FowBoard(fen)
                    assert board.turn == (side == 'white') and observation(board, history.side) == history.current
                    roots.append(dict(fen=fen, **reply_info(board, m['move'], history.side)))
                guard = m['kingGuard'] or {}
                rows.append(dict(game=item['label'], role=role, side=side, ply=m['ply'], move=m['move'],
                    source=m['source'], observation=history.current, currentWorlds=m['currentWorlds'],
                    complete=m['enumerationComplete'], truncated=m['truncated'],
                    clock=m['inputClockSeconds'], allowance=m['budgetSeconds'], seconds=m['decisionSeconds'],
                    beliefSeconds=m['beliefSeconds'], idle=m['idleBeliefBudget'], treeNodes=m['treeNodes'],
                    iterations=m['iterations'], searchInterrupted=m['searchInterrupted'], guards=m['guards'],
                    risk=guard.get('counts', {}).get(m['move']), value=guard.get('values', {}).get(m['move']),
                    zeroRiskAlternatives=sum(n > 0 and k == 0 for n,k in guard.get('counts', {}).values()),
                    rootCount=len(roots), exposedRoots=sum(r['kingExposed'] for r in roots),
                    recapturableRoots=sum(bool(r['recaptureReplies']) for r in roots), roots=roots))
    save(out/'private-roots.json', dict(rows=rows, games=plan['games'], refereeTruthIncluded=False))
    return dict(passed=True, decisions=len(rows), privateSha256=sha(out/'private-roots.json'),
                rootVisits=sum(r['rootCount'] for r in rows), prefixDecisions=prefix['decisions'], newGames=0)


def label(plan, out):
    import chess
    from referee import FowBoard, make_frame, observation
    seal = read(out/'extraction.json'); assert seal['privateSha256'] == sha(out/'private-roots.json')
    private = read(out/'private-roots.json'); cohort = read(ROOT/plan['cohortProtocol']); root = ROOT/cohort['output']
    lookup = {(r['game'], r['ply']):r for r in private['rows']}; assert len(lookup) == len(private['rows'])
    labels = []
    for item in plan['games']:
        folder = root/'matches'/item['label']/'game'; game = read(folder/'summary.json')['games'][0]
        replay = read(folder/game['replay']); board = FowBoard()
        for frame in replay['frames']:
            if frame['ply']: board.push(chess.Move.from_uci(frame['move']))
            assert make_frame(board, frame['clocks'])['board'] == frame['board']
            row = lookup.get((item['label'], frame['ply']))
            if row is None: continue
            side = row['side'] == 'white'; assert board.turn == side and observation(board, side) == row['observation']
            actual = reply_info(board, row['move'], side)
            assert replay['frames'][frame['ply']+1]['move'] == row['move']
            if actual['kingExposed'] and not actual['royalCapture']:
                assert frame['ply'] == len(replay['frames'])-2 and replay['reason'] == 'King capturable'
            next_move = replay['frames'][frame['ply']+2]['move'] if frame['ply']+2 < len(replay['frames']) else None
            labels.append(dict(game=item['label'], role=row['role'], side=row['side'], ply=row['ply'],
                move=row['move'], actual=actual, actualReply=next_move,
                chosenPieceImmediatelyRecaptured=next_move in actual['recaptureReplies'],
                actualPlacementInRoots=any(FowBoard(r['fen']).board_fen() == board.board_fen() for r in row['roots']),
                recordedActualReplyRepresented=bool(next_move) and any(next_move in r['recaptureReplies'] for r in row['roots'])))
    assert len(labels) == len(private['rows'])
    save(out/'postgame-labels.json', dict(privateSha256=seal['privateSha256'], rows=labels))
    totals = {role:dict(decisions=sum(r['role'] == role for r in private['rows']),
                       emergencies=sum(r['role'] == role and r['source'] == 'emergency' for r in private['rows']),
                       immediateRecaptures=sum(r['role'] == role and r['chosenPieceImmediatelyRecaptured'] for r in labels))
              for role in ('candidate', 'parent')}
    save(out/'audit.json', dict(passed=True, games=2, decisions=len(labels), rootVisits=seal['rootVisits'],
        prefixDecisions=seal['prefixDecisions'], privateSha256=seal['privateSha256'],
        labelSha256=sha(out/'postgame-labels.json'), groups=totals, newGames=0, strengthEvidence=False,
        limitations='Descriptive first completed pair, not an arm ranking. Recapturable-root counts describe '
        'recorded sampled boards, not posterior probabilities or opponent intent. Root absence is not main-belief '
        'absence. No Stockfish calls, fresh worlds, alternative policies, continuation rollouts or tuning.'))


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=('extract', 'label')); a = p.parse_args(); plan = read(a.plan); out = ROOT/plan['output']
    if a.stage == 'extract': save(out/'extraction.json', extract(plan, out)); return
    if a.stage == 'label': label(plan, out); return
    with locked_job(a.plan) as job:
        for stage in ('extract', 'label'):
            job.run(stage, [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(), '--stage', stage], plan['processSeconds'])


if __name__ == '__main__': main()
