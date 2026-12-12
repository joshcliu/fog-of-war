"""Passive replay audit: no bot, search, or evaluator is invoked.

The preselected sample is descriptive. Private observations establish what was
visible; referee truth is used afterward to verify rules and describe consequences.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.arena_v3_survey.analyze import decision_audit, material, quantiles


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    selection_path = args.directory / 'replay-selection.json'
    selection = json.loads(selection_path.read_text())
    records, hashes = [], {str(selection_path): sha(selection_path)}
    for chosen in selection['selected']:
        gid, color = chosen['id'], chosen['color']
        side = color == 'white'
        index = 0 if side else 1
        replay_path = args.directory / 'replays' / (gid + '.json')
        diagnostic_path = args.directory / 'diagnostics' / (gid + '.json')
        replay = json.loads(replay_path.read_text())
        diagnostic = json.loads(diagnostic_path.read_text())
        hashes[str(replay_path)] = sha(replay_path)
        hashes[str(diagnostic_path)] = sha(diagnostic_path)
        assert replay[color] == 'Fogitos' and replay[color+'Version'] == 4
        assert replay['id'] == gid
        assert replay['timeControl'] == {'baseSeconds': 180.0, 'incrementSeconds': 2.0}
        frames = replay['frames']
        board = FowBoard()
        repetition = Counter({position_key(board): 1})
        boards, decisions, times = [], [], []
        for i, frame in enumerate(frames):
            assert frame['ply'] == i
            if i:
                assert outcome(board, repetition) is None, (gid, i, 'premature end')
                move = chess.Move.from_uci(frame['move'])
                assert move in fow_moves(board), (gid, i, 'illegal move')
                mover_index = 0 if board.turn else 1
                assert abs(frame['clocks'][1-mover_index] - frames[i-1]['clocks'][1-mover_index]) < 1e-5
                elapsed = frames[i-1]['clocks'][mover_index] + 2 - frame['clocks'][mover_index]
                assert elapsed >= -1e-5 and frame['clocks'][mover_index] > 0
                if board.turn == side:
                    row = decision_audit(board, frames[i-1][color], move, side, i-1)
                    row['seconds'] = elapsed
                    row['inputClock'] = frames[i-1]['clocks'][index]
                    decisions.append(row)
                    times.append(elapsed)
                board.push(move)
                repetition[position_key(board)] += 1
            assert frame['board'] == ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
            assert frame['white'] == observation(board, True)
            assert frame['black'] == observation(board, False)
            boards.append(board.copy(stack=False))
        assert outcome(board, repetition) == (replay['result'], replay['reason'])
        captures = []
        for row in decisions:
            p = row['ply']
            if p+2 >= len(frames):
                continue
            reply = chess.Move.from_uci(frames[p+2]['move'])
            victim = boards[p+1].piece_at(reply.to_square)
            if victim and victim.color == side and victim.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
                captures.append(dict(ply=p, move=row['move'], reply=reply.uci(), victim=victim.symbol(),
                    balanceBefore=material(boards[p], side),
                    balanceAfterReply=material(boards[p+2], side),
                    balanceAfterNextOwnMove=material(boards[p+3], side) if p+3 < len(boards) else None,
                    privateObservation=row['privateObservation']))
        records.append(dict(game=gid, link='https://www.mit.edu/~6.7980/fow/?tab=arena&game='+gid,
            side=color, outcome=chosen['outcome'], opponent=replay['black' if side else 'white'],
            plies=len(frames)-1, finalClock=frames[-1]['clocks'][index],
            moveSeconds=quantiles(times), finalMaterialBalance=material(board, side),
            publicReports=diagnostic['reports'], publicWarnings=diagnostic.get('warnings', []),
            protocolTruncated=diagnostic.get('protocol', {}).get('truncated'),
            lastDecision=decisions[-1], lastSixDecisions=decisions[-6:],
            knownAttacksAfterOwnMove=[r for r in decisions if any(a['knownAttackBeforeMove'] for a in r['attackersAfterMove'])],
            pieceLossWindows=captures))
    for p in [Path(__file__), ROOT/'vendor/mit-starter/referee.py', ROOT/'benchmarks/arena_v3_survey/analyze.py']:
        hashes[str(p)] = sha(p)
    report = dict(createdAt=datetime.now(timezone.utc).isoformat(), selection=selection,
        passedRulesAudit=True, engineCalls=0, games=records, evidenceHashes=hashes,
        limitations=['Four outcome-stratified examples do not estimate strength or mechanism prevalence.',
            'Public telemetry does not identify search, emergency, belief support or guard status.',
            'Retrospective true-safe moves are one-ply facts, not guaranteed wins or private-knowledge certificates.',
            'No referee truth is supplied to a bot; the audit invokes no bot.'])
    with args.output.open('x') as handle:
        json.dump(report, handle, indent=2)
        handle.write('\n')
    print(json.dumps([dict(game=r['game'], outcome=r['outcome'], plies=r['plies'],
        knownAttackPlies=[x['ply'] for x in r['knownAttacksAfterOwnMove']],
        lastMove=r['lastDecision']['move'], finalClock=r['finalClock']) for r in records]))


if __name__ == '__main__':
    main()
