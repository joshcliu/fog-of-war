"""Audit saved private guard decisions first; inspect referee truth afterward."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--summary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    import chess
    from referee import FowBoard, fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory, infer_ep
    study = json.loads(args.summary.read_text())
    rows = []
    for game in study['games']:
        selected = [r for r in game['metrics'] if (r.get('kingGuard') or {}).get('changed')
                    or r['source'] == 'emergency']
        if not selected:
            continue
        replay = json.loads((args.summary.parent/game['replay']).read_text())
        side = game['color'] == 'white'
        history = PrivateHistory(side)
        targets = {r['ply']: r for r in selected}
        for frame in replay['frames']:
            history.accept(frame[game['color']])
            metric = targets.get(frame['ply'])
            if metric is None:
                continue
            guard = metric['kingGuard']
            legal = {m.uci() for m in history.legal_moves()}
            assert set(guard['counts']) == legal
            alternatives = [metric['move']]
            if guard.get('changed'):
                alternatives.append(guard['input'])
                assert guard['counts'][guard['output']] == [guard['worlds'], 0]
                assert max(guard['values'].values()) - guard['values'][guard['output']] <= .2
            else:
                alternatives.extend(g['output'] for g in metric['guards'] if g['completed'])
                alternatives.extend(g['input'] for g in metric['guards'])
            alternatives = sorted(set(alternatives))
            assert set(alternatives) <= legal
            record = dict(seed=game['seed'], color=game['color'], ply=metric['ply'],
                score=game['score'], source=metric['source'], move=metric['move'],
                error=metric['error'], guardChanged=guard.get('changed', False),
                privateCounts={m:guard['counts'][m] for m in alternatives},
                privateValues={m:guard['values'].get(m) for m in alternatives},
                privateObservation=frame[game['color']], strengthEvidence=False)
            # Retrospective board is never supplied to a deciding bot.
            truth = FowBoard(None)
            truth.set_piece_map({s:chess.Piece.from_symbol(c) for s,c in enumerate(frame['board']) if c != '-'})
            truth.turn = side
            truth.castling_rights = history.rights
            truth.ep_square = infer_ep(history.previous, history.current, side)
            risks = {}
            for name in alternatives:
                move = chess.Move.from_uci(name)
                assert move in fow_moves(truth)
                after = truth.copy(stack=False)
                after.push(move)
                king = after.king(side)
                risks[name] = after.king(not side) is not None and (
                    king is None or after.is_attacked_by(not side, king))
            record['postHocActualImmediateDanger'] = risks
            rows.append(record)
    with args.output.open('x') as stream:
        json.dump(dict(rows=rows, strengthEvidence=False,
            caveat='An actual escape is not a counterfactual win; no new games or decisions.'), stream, indent=2)


if __name__ == '__main__':
    main()
