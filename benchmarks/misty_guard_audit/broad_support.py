"""Reconstruct exact saved beliefs from complete private checkpoints.

No bot search or move selection. Broader risk samples are drawn before truth
audit. Resource-limited or pruned reconstruction cannot masquerade as exact.
"""
import argparse
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    import chess
    from referee import FowBoard, fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory, infer_ep
    from benchmarks.misty_uci.adapter import LedgerEnumerator
    plan = json.loads(args.plan.read_text())
    args.output.mkdir(parents=True, exist_ok=False)
    rows = []

    def save(name, data):
        (args.output/name).write_text(json.dumps(data, indent=2)+'\n')

    def risks(fens, moves, side):
        worlds = [FowBoard(fen) for fen in fens]
        counts = {move.uci(): [0, 0] for move in moves}
        start = time.monotonic()
        for world in worlds:
            legal = set(fow_moves(world))
            for move in moves:
                if move not in legal:
                    continue
                used = counts[move.uci()]
                used[0] += 1
                after = world.copy(stack=False)
                after.push(move)
                if after.king(not side) is not None:
                    king = after.king(side)
                    used[1] += king is None or after.is_attacked_by(not side, king)
        return {key:dict(used=value[0], dangerous=value[1],
            fraction=value[1]/value[0] if value[0] else None)
            for key,value in counts.items()}, time.monotonic()-start

    for index, item in enumerate(plan['cases']):
        started = time.monotonic()
        game = json.loads((ROOT/item['replay']).read_text())
        metrics = [json.loads(line) for line in (ROOT/item['metrics']).read_text().splitlines()]
        target = next(row for row in metrics if row['ply']==item['ply'])
        checkpoints = [row for row in metrics if row['ply']<=item['ply']
            and row['enumerationComplete'] and not row['truncated']
            and row['currentWorlds']>0 and len(set(row['roots']))==row['currentWorlds']]
        checkpoint = max(checkpoints, key=lambda row:row['ply']) if checkpoints else None
        first = checkpoint['ply'] if checkpoint else 0
        fens = checkpoint['roots'] if checkpoint else [chess.STARTING_FEN]
        side = item['color']=='white'
        enum = LedgerEnumerator(side, plan['sampleSeed']+index, fens)
        history = PrivateHistory(side)
        frames = {frame['ply']:frame for frame in game['frames']}
        by_ply = {row['ply']:row for row in metrics}
        for ply in range(item['ply']+1):
            frame = frames[ply]
            obs = history.accept(frame[item['color']])
            if ply<=first:
                continue
            mover = ply%2==1
            if mover==side:
                # Only the player's own recorded action enters its transition.
                enum.update_own_move(chess.Move.from_uci(by_ply[ply-1]['move']), obs)
            else:
                enum.update_opp_move(obs)
        deadline = started+plan['reconstructionSecondsPerCase']
        while not enum.native.finished() and time.monotonic()<deadline:
            enum.native.advance(min(1., max(0., deadline-time.monotonic())),4096)
        state = enum.native.stats()
        if not state[3] or state[4]:
            rows.append(dict(id=item['id'], group=item['group'], ply=item['ply'],
                available=False, reason='reconstruction deadline or retention', stats=state))
            save('summary.json',dict(rows=rows,strengthEvidence=False))
            continue
        assert enum.size==target['currentWorlds'], (item['id'],enum.size,target['currentWorlds'])
        all_fens = enum.native.get_by_index(list(range(enum.size)))
        assert set(target['roots'])<=set(all_fens), (item['id'],'saved roots absent')
        observation = frames[item['ply']][item['color']]
        for fen in all_fens:
            board = FowBoard(fen)
            assert board.turn==side
            for square,symbol in enumerate(observation):
                piece = board.piece_at(square)
                assert symbol=='?' or symbol==(piece.symbol() if piece else '-'), (item['id'],square)
        selected = random.Random(plan['sampleSeed']+index).sample(all_fens,min(plan['sampleCap'],len(all_fens)))
        legal = sorted(history.legal_moves(),key=lambda move:move.uci())
        broad, scan_seconds = risks(selected,legal,side)
        narrow, _ = risks(target['roots'],legal,side)
        chosen = target['move']
        assert chosen in broad and broad[chosen]['used']
        best = min(value['fraction'] for value in broad.values() if value['used'])
        best_moves = [key for key,value in broad.items() if value['fraction']==best]
        # Save only private data for future oracle/native comparison.
        save(item['id']+'-private.json',dict(side=side,ply=item['ply'],observation=observation,
            selectedFens=selected,legalMoves=[move.uci() for move in legal],risk=broad,
            chosen=chosen,checkpointPly=first,completeWorlds=enum.size))
        # Referee truth is not involved in reconstruction, sampling or risk.
        truth = FowBoard(None)
        truth.set_piece_map({square:chess.Piece.from_symbol(symbol)
            for square,symbol in enumerate(frames[item['ply']]['board']) if symbol!='-'})
        truth.turn=side;truth.castling_rights=history.rights
        truth.ep_square=infer_ep(history.previous,history.current,side)
        actual,_=risks([truth.fen(en_passant='fen')],legal,side)
        rows.append(dict(id=item['id'],group=item['group'],ply=item['ply'],available=True,
            checkpointPly=first,worlds=enum.size,sampleWorlds=len(selected),
            originalChosenRisk=narrow[chosen],broadChosenRisk=broad[chosen],
            broadMinimumRisk=best,broadMinimumRiskMoves=best_moves,
            strictlySaferAvailable=broad[chosen]['fraction']>best,
            privateScanSeconds=scan_seconds,reconstructionAndAuditSeconds=time.monotonic()-started,
            truthAudit=dict(placementInCompleteBelief=any(FowBoard(fen).board_fen()==truth.board_fen() for fen in all_fens),
                placementInSample=any(FowBoard(fen).board_fen()==truth.board_fen() for fen in selected),
                chosenDangerous=actual[chosen]['fraction']==1.,
                saferPrivateMovesAlsoTruthSafe=[key for key in best_moves if actual[key]['fraction']==0.]),
            strengthEvidence=False))
        save('summary.json',dict(rows=rows,strengthEvidence=False))
    gate=dict(passed=all(row['available'] for row in rows)
        and any(row['available'] and row['strictlySaferAvailable'] for row in rows if row['group']=='development'),
        rule='All reconstructions exact, at least one development distinction; enables native diagnostic only, never games.',
        strengthEvidence=False)
    save('gate.json',gate)


if __name__=='__main__':
    main()
