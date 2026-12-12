"""Saved-position analysis only: private roots first, referee truth afterward.

No new search, sampling, training, or scored game. Fractions describe saved
roots, not calibrated probabilities. A safer immediate move need not win.
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    import chess
    from referee import FowBoard, fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory
    plan = json.loads(args.plan.read_text())
    rows = []

    def risk(board, move, side):
        if move not in fow_moves(board):
            return None
        after = board.copy(stack=False)
        after.push(move)
        # Capturing the enemy king ends the game before any reply.
        if after.king(not side) is None:
            return False
        king = after.king(side)
        return king is None or after.is_attacked_by(not side, king)

    for item in plan['games']:
        game = json.loads((ROOT/item['replay']).read_text())
        metrics = [json.loads(line) for line in (ROOT/item['metrics']).read_text().splitlines()]
        chosen_rows = metrics[-plan['lastDecisionsPerGame']:]
        targets = {row['ply']: row for row in chosen_rows}
        side = item['color'] == 'white'
        history = PrivateHistory(side)
        for frame in game['frames']:
            history.accept(frame[item['color']])
            ply = frame['ply']
            if ply not in targets:
                continue
            metric = targets[ply]
            legal = sorted(history.legal_moves(), key=lambda move: move.uci())
            chosen = chess.Move.from_uci(metric['move'])
            assert chosen in legal, (item['id'], ply, 'saved move not privately legal')
            worlds = [FowBoard(fen) for fen in metric['roots']]
            observation = frame[item['color']]
            for world in worlds:
                assert world.turn == side
                for square, symbol in enumerate(observation):
                    piece = world.piece_at(square)
                    actual = piece.symbol() if piece else '-'
                    assert symbol == '?' or symbol == actual, (item['id'], ply, square)
            start = time.monotonic()
            scores = {}
            for move in legal:
                values = [value for world in worlds if (value := risk(world, move, side)) is not None]
                scores[move.uci()] = dict(used=len(values), dangerous=sum(values),
                    fraction=sum(values)/len(values) if values else None)
            seconds = time.monotonic()-start
            valid = {key: value for key, value in scores.items() if value['used']}
            best = min((value['fraction'] for value in valid.values()), default=None)
            alternatives = [key for key, value in valid.items() if value['fraction'] == best]
            # Only now inspect the referee board, for retrospective auditing.
            truth = FowBoard(None)
            truth.set_piece_map({sq: chess.Piece.from_symbol(symbol)
                for sq, symbol in enumerate(frame['board']) if symbol != '-'})
            truth.turn = side
            truth.castling_rights = history.rights
            from benchmarks.misty_bridge.adapter import infer_ep
            truth.ep_square = infer_ep(history.previous, history.current, side)
            truth_risks = {move.uci(): risk(truth, move, side) for move in legal}
            assert all(value is not None for value in truth_risks.values()), (item['id'], ply)
            rows.append(dict(game=item['id'], ply=ply, move=chosen.uci(),
                source=metric['source'], worlds=len(worlds), support=metric['snapshot']['coverage'],
                guardIncomplete=metric['guardIncomplete'], guards=metric['guards'],
                privateRootRisks=scores, minimumPrivateRisk=best, minimumPrivateRiskMoves=alternatives,
                chosenPrivateRisk=scores[chosen.uci()],
                privateScanSeconds=seconds,
                postHocTruth=dict(chosenDangerous=truth_risks[chosen.uci()],
                    safeLegalMoves=[key for key, value in truth_risks.items() if not value],
                    truthPlacementInRoots=any(world.board_fen()==truth.board_fen() for world in worlds)),
                strengthEvidence=False))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        json.dump(dict(rows=rows, strengthEvidence=False,
            caveat='Saved sampled roots are not calibrated probabilities; safer one-ply moves need not win.'), stream, indent=2)


if __name__ == '__main__':
    main()
