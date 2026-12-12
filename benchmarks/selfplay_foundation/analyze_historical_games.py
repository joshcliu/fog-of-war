"""Passive material and private-sighting evidence from already closed games.

This runs no bots, inference or counterfactual search. Referee truth is used only
after the recorded decisions; visibility labels refer to the player's actual
private observation before its preceding move.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard
from benchmarks.selfplay_foundation.audit_training import loss_evidence
from benchmarks.selfplay_foundation.certified_policy_pilot import read, sha

VALUES = dict(p=1, n=3, b=3, r=5, q=9, k=0)


def analyze(game, side):
    color = 'white' if side else 'black'; board = FowBoard()
    frames = game['frames']; captures = []; material = []
    logs = [json.loads(x) for x in game['privateDiagnostics'][color].splitlines()]
    decisions = {r['ply']: r for r in logs[1:]}
    last_own = None
    for ply, frame in enumerate(frames[:-1]):
        move = chess.Move.from_uci(frames[ply + 1]['move']); mover = board.turn
        if mover == side: last_own = ply
        piece = board.piece_at(move.from_square)
        captured_square = move.to_square
        if board.is_en_passant(move): captured_square += -8 if mover else 8
        captured = board.piece_at(captured_square)
        if captured and captured.color == side and mover != side:
            row = dict(capturePly=ply, captureMove=move.uci(), lostPiece=captured.symbol(),
                value=VALUES[captured.symbol().lower()], captor=piece.symbol(),
                beforeOurLastMovePly=last_own)
            if last_own is not None:
                observed = frames[last_own][color]
                seen = [i for i in range(last_own + 1) if frames[i][color][move.from_square] == piece.symbol()]
                row.update(precedingOwnMove=frames[last_own + 1]['move'],
                    precedingMoveProbability=decisions[last_own]['probability'],
                    precedingValue=decisions[last_own]['value'],
                    captorVisibleOnOriginalSquare=observed[move.from_square] == piece.symbol(),
                    captorSquareLastSeenPly=seen[-1] if seen else None,
                    privateObservation=observed)
            captures.append(row)
        prior = board.copy(stack=False); board.push(move)
        totals = {c:sum(VALUES[p.symbol().lower()] for p in board.piece_map().values() if p.color == c)
                  for c in (True, False)}
        material.append(dict(ply=ply + 1, own=totals[side], opponent=totals[not side]))
    return dict(result=game['result'], reason=game['reason'], plies=len(frames)-1,
        material=material, piecesLost=captures,
        terminalEvidence=loss_evidence(prior, move, board, mover) if game['reason']=='King capturable' else None,
        finalPrivateDecision=decisions[max(decisions)],
        limitation='Material/sighting descriptions are post-decision evidence, not guaranteed better private-information alternatives.')


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    assert not args.output.exists();plan=read(args.plan);folder=ROOT/plan['output']
    progress=read(folder/'progress.json');records=[]
    for spec,row in zip(plan['games'],progress['games']):
        assert row['id']==spec['id']
        if not row.get('auditPassed'):continue
        path=folder/spec['id']/'replay.json'; game=read(path)
        records.append(dict(id=spec['id'],side='white' if spec['white'] else 'black',score=row['score'],
            replay=str(path.relative_to(ROOT)),replaySha256=sha(path),**analyze(game,spec['white'])))
    report=dict(checkedAt=datetime.now(timezone.utc).isoformat(),partial=len(records)<24,
        planSha256=sha(args.plan),analysisSha256=sha(__file__),games=records,
        policyCalls=0,engineCalls=0,newGames=0)
    with args.output.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(dict(games=len(records),points=sum(r['score'] for r in records),partial=report['partial'])))


if __name__=='__main__':main()
