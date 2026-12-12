"""Postgame material-loss audit of the six already-selected Foggy Fischer games.

No bot decisions or opponent implementation claims. Full boards are retrospective.
"""
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves
from benchmarks.arena_v3_survey.analyze import material, VALUES


def main():
    base=ROOT/'results/arena-fogitos-v3-monitor'
    survey=json.loads((base/'survey-analysis-2026-11-05.json').read_text())
    signatures={r['game']:r for r in json.loads((base/'survey-emergency-signatures-2026-11-05.json').read_text())['games']}
    rows=[]
    for game in survey['games']:
        if game['opponent']!='Foggy Fischer':continue
        frames=json.loads((base/'replays'/(game['game']+'.json')).read_text())['frames']
        side=game['color']=='white';b=FowBoard();previous=None;captures=[];timing=[]
        for i,frame in enumerate(frames[1:],1):
            move=chess.Move.from_uci(frame['move'])
            assert move in fow_moves(b)
            if b.turn==side:
                previous=(b.copy(stack=False),frames[i-1][game['color']],move)
            else:
                ix=1 if side else 0
                timing.append(frames[i-1]['clocks'][ix]+2-frame['clocks'][ix])
                victim=b.piece_at(move.to_square)
                if victim and victim.color==side and VALUES[victim.symbol().lower()]>=3 and previous:
                    before,obs,ownmove=previous
                    attacker=b.piece_at(move.from_square)
                    known=obs[move.from_square]==attacker.symbol()
                    if attacker.piece_type in (chess.ROOK,chess.BISHOP,chess.QUEEN):
                        known=known and all(s==ownmove.from_square or obs[s]=='-' for s in chess.SquareSet(chess.between(move.from_square,move.to_square)))
                    after=b.copy(stack=False);after.push(move)
                    own_gain=material(b,side)-material(before,side)
                    reply_gain=None
                    if i+1<len(frames):
                        following=after.copy(stack=False);following.push_uci(frames[i+1]['move'])
                        reply_gain=material(following,side)-material(after,side)
                    captures.append(dict(ply=i-1,ourPreviousMove=ownmove.uci(),reply=move.uci(),
                        lost=victim.symbol(),lostValue=VALUES[victim.symbol().lower()],attacker=attacker.symbol(),
                        attackerWasVisible=obs[move.from_square]==attacker.symbol(),
                        attackPathKnownBeforeOurMove=known,
                        movedVictimIntoCapture=ownmove.to_square==move.to_square,
                        precedingOwnMaterialGain=own_gain,followingOwnMaterialGain=reply_gain,
                        materialAfter=material(after,side),privateBeforeOurMove=obs,
                        previousFen=before.fen(en_passant='xfen')))
            b.push(move)
        rows.append(dict(game=game['game'],color=game['color'],score=game['score'],
            finalMaterial=game['material'],maximumMaterial=game['maximumMaterial'],
            emergencyMatchingTail=signatures[game['game']]['consecutiveMatchingTail'],
            longestEmergencyMatchingRun=signatures[game['game']]['longestMatchingRun'],
            opponentMoveSecondsMedian=statistics.median(timing),captures=captures))
    assert len(rows)==6
    result=dict(scope='All six Foggy Fischer v4 games in the frozen150-game survey; retrospective development analysis',
        points=sum(r['score'] for r in rows),games=rows,
        limitations=['No implementation or randomness inference from move timing.',
            'Visible capture threats may be intentional trades or sacrifices; this is not a blunder classifier.',
            'No rerun, new bot decision, parameter selection or independent strength evidence.'])
    out=base/'survey-foggy-detail-2026-11-05.json'
    with out.open('x') as stream:stream.write(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(games=len(rows),points=result['points'],lossesWithoutMatchingEmergencyTail=sum(r['score']==0 and not r['emergencyMatchingTail'] for r in rows))))


if __name__=='__main__':main()
