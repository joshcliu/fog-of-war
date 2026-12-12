"""Describe earlier deterioration in all completed population games.

Full boards and opponent moves are post-game labels only. No replay is selected
or dropped by outcome; no policy, threshold or root distribution is changed.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import signal
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.compute_slot import compute_slot


def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def material(board, side):
    values={'p':1,'n':3,'b':3,'r':5,'q':9,'k':0}
    return sum(values[p.symbol().lower()]*(1 if p.color==side else -1)
               for p in board.piece_map().values())


def inspect(folder):
    assert read(folder/'audit.json')['passed']
    summary=read(folder/'summary.json')
    replay=read(folder/'replay.json')
    side=summary['color']=='white'
    rows=[json.loads(line) for line in (folder/'candidate.jsonl').read_text().splitlines()]
    board=referee.FowBoard();boards=[]
    for frame in replay['frames']:
        if frame['ply']:board.push_uci(frame['move'])
        assert frame['white']==referee.observation(board,True)
        assert frame['black']==referee.observation(board,False)
        boards.append(board.copy(stack=False))
    balances=[material(boards[row['ply']],side) for row in rows]
    persistent=next((i for i in range(len(rows)-2) if all(n<=-3 for n in balances[i:i+3])),None)
    swings=[]
    for i in range(len(rows)-1):
        row,following=rows[i:i+2];ply=row['ply']
        assert following['ply']==ply+2 and replay['frames'][ply+1]['move']==row['move']
        delta=balances[i+1]-balances[i]
        if delta>=-3:continue
        reply=replay['frames'][ply+2]['move']
        reply_legal=reply_material=truth_present=0
        for fen in row['roots']:
            root=referee.FowBoard(fen)
            assert root.turn==side and referee.observation(root,side)==replay['frames'][ply][summary['color']]
            before=material(root,side)
            truth_present+=root.board_fen()==boards[ply].board_fen()
            root.push_uci(row['move'])
            legal={m.uci():m for m in referee.fow_moves(root)}
            if reply in legal:
                reply_legal+=1;root.push(legal[reply])
                reply_material+=material(root,side)<before
        private=replay['frames'][ply][summary['color']]
        origin=referee.chess.Move.from_uci(reply).from_square
        swings.append(dict(ply=ply,move=row['move'],replyPosthoc=reply,materialDeltaPosthoc=delta,
            beforePosthoc=balances[i],afterPosthoc=balances[i+1],source=row['source'],
            worlds=row['currentWorlds'],coverage=(row.get('snapshot') or {}).get('coverage'),
            roots=len(row['roots']),actualPlacementRootsPosthoc=truth_present,
            replyLegalInRootsPosthoc=reply_legal,replyLosesMaterialInRootsPosthoc=reply_material,
            replyOriginWasHidden=private[origin]=='?',privateObservation=private,commits=row['commits'],
            kingGuard=row.get('kingGuard'),guardIncomplete=row.get('guardIncomplete')))
    return dict(id=summary['id'],score=summary['score'],opponent=summary['opponent'],
        persistentDeficitPly=rows[persistent]['ply'] if persistent is not None else None,
        finalMaterialBeforeOwnMove=balances[-1],materialSwings=swings,
        emergencyPlies=[r['ply'] for r in rows if r['source']=='emergency'])


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    def timeout(*_):raise TimeoutError('Passive analysis wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            games=[inspect(ROOT/name) for name in plan['gameFolders']];assert len(games)==72
            totals={}
            for label,predicate in [('all',lambda r:True),('wins',lambda r:r['score']==1),
                                    ('draws',lambda r:r['score']==.5),('losses',lambda r:r['score']==0)]:
                selected=[r for r in games if predicate(r)];swings=[s for g in selected for s in g['materialSwings']]
                totals[label]=dict(games=len(selected),persistentDeficitGames=sum(g['persistentDeficitPly'] is not None for g in selected),
                    finalDeficitAtLeastFive=sum(g['finalMaterialBeforeOwnMove']<=-5 for g in selected),
                    gamesWithSwing=sum(bool(g['materialSwings']) for g in selected),swings=len(swings),
                    swingsWithRoots=sum(s['roots']>0 for s in swings),
                    replyAbsentFromSavedRoots=sum(s['roots']>0 and s['replyLegalInRootsPosthoc']==0 for s in swings),
                    replyRepresentedInSavedRoots=sum(s['replyLegalInRootsPosthoc']>0 for s in swings),
                    replyOriginHidden=sum(s['replyOriginWasHidden'] for s in swings),
                    firstSwingBeforeFirstEmergency=sum(bool(g['materialSwings']) and (not g['emergencyPlies'] or g['materialSwings'][0]['ply']<min(g['emergencyPlies'])) for g in selected))
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            result=dict(passed=True,summary=totals,games=games,truthOnlyPosthoc=True,descriptiveOnly=True,
                thresholds='persistent: at most -3 material for3own observations; swing: two-ply drop strictly greater than3',
                samplesAreNotProbabilities=True,strengthEvidence=False,newPolicy=False,defaultChanged=False)
            (out/'review.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(totals,indent=2))
    except BaseException as error:
        (out/'failure.json').write_text(json.dumps(dict(error=repr(error)),indent=2)+'\n');raise
    finally:signal.alarm(0)


if __name__=='__main__':main()
