"""Trace every terminal attacker to its arrival and the last available private sighting."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import referee
from benchmarks.rc1_hidden_style.study import OUT as STYLE, load_game
from benchmarks.submission_composition.study import read, save, sha

ID='local-rc1-terminal-attacker-history-2026-11-19-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID


def inventory():
    public=read(STYLE/'public-inventory.json')
    rows=[dict(domain='arena',seat=None,cohort='heldout',**s) for s in public if s['split']=='test']
    for s in read(STYLE/'linux-inventory.json'):
        spec=read((ROOT/s['path']).with_name('spec.json'))
        rows.append(dict(domain=spec['arm'],seat=spec['color'],cohort=s['path'].split('/')[1],**s))
    assert sum(r['seat'] is not None for r in rows)==288
    return rows


def inspect(row):
    path=ROOT/row['path']
    assert sha(path)==row['fileHash']
    game=load_game(path)
    res=dict(domain=row['domain'],game=row['game'],path=row['path'],sha256=row['fileHash'],
             cohort=row['cohort'],reason=game['reason'],result=game['result'])
    if game['reason']!='King capturable':
        return res
    frames=game['frames']
    end=len(frames)-1
    board=referee.FowBoard()
    for f in frames[1:]:
        board.push(board.parse_uci(f['move']))
    winner,defender=board.turn,not board.turn
    side='white' if defender else 'black'
    assert game['result']==('1-0' if winner else '0-1')
    res['loser']=side
    if row['seat'] and side!=row['seat']:
        return res
    king=board.king(defender)
    attacking=list(board.attackers(winner,king))
    assert attacking
    sources=[]
    for sq in attacking:
        piece=board.piece_at(sq).symbol()
        t=end
        while t and frames[t-1]['board'][sq]==piece:
            t-=1
        assert t!=end  # the loser's move cannot insert a winning piece
        seen=[k for k in range(t,end) if frames[k][side][sq]==piece]
        sources.append(dict(square=chess.square_name(sq),piece=piece,arrived=t,fromLastReply=t==end-1 and t>0,
                            earlierSighting=bool(seen),mostRecentSeen=seen[-1] if seen else None,
                            knownStart=t==0,visible=frames[end-1][side][sq]==piece))
    final=board.pop()
    assert frames[-2][side]==referee.observation(board,defender)
    pre=board.king(defender)
    before=set(board.attackers(winner,pre))
    escapes=[]
    for a in referee.fow_moves(board):
        board.push(a)
        if not board.is_attacked_by(winner,board.king(defender)):
            escapes.append(a.uci())
        board.pop()
    earlier=set()
    if board.move_stack:
        board.pop()
        earlier=set(board.attackers(winner,board.king(defender)))
    for sq,s in zip(attacking,sources):
        # Before the previous enemy turn, an identical attacker at a different
        # square would be a different question. Count only this same stationary square.
        s['threatBeforeLastEnemyMove']=s['arrived']<=end-2 and sq in earlier
        s['threatBeforeLoserMove']=sq in before
    arrivals=sum(s['fromLastReply'] for s in sources)
    mode='stationary' if arrivals==0 else 'lastReply' if arrivals==len(sources) else 'mixed'
    res.update(sources=sources,mode=mode,plies=end,losingMove=final.uci(),
               enemyPreviousMove=frames[-2]['move'],escapes=escapes,kingMove=king!=pre,
               hidden=all(not s['visible'] for s in sources),anySourceKnown=any(s['knownStart'] or s['earlierSighting'] for s in sources),
               alreadyUnderAttack=bool(before),sameAttackerBefore=any(s['threatBeforeLoserMove'] for s in sources),
               sameAttackerTwoPliesEarlier=any(s['threatBeforeLastEnemyMove'] for s in sources),
               previousViewChanged=end>=2 and frames[-2][side]!=frames[-3][side])
    return res


def summary(rows):
    cases=[r for r in rows if 'mode' in r]
    hidden=[r for r in cases if r['mode']=='stationary' and r['hidden']]
    return dict(games=len(rows),reasons=dict(Counter(r['reason'] for r in rows)),losses=len(cases),
                arrival=dict(Counter(r['mode'] for r in cases)),avoidable=sum(bool(r['escapes']) for r in cases),
                stationaryWithEscape=sum(bool(r['escapes']) and r['mode']=='stationary' for r in cases),
                hiddenStationary=len(hidden),hiddenStationaryPreviouslyKnown=sum(r['anySourceKnown'] for r in hidden),
                hiddenStationaryAlreadyAttacking=sum(r['sameAttackerBefore'] for r in hidden),
                hiddenStationaryAttackTwoPliesEarlier=sum(r['sameAttackerTwoPliesEarlier'] for r in hidden),
                hiddenStationaryExposedByKingMove=sum(r['kingMove'] and not r['alreadyUnderAttack'] for r in hidden),
                examples=[r['game'] for r in hidden[:3]])


if __name__=='__main__':
    OUT.mkdir(exist_ok=False)
    with ProcessPoolExecutor(max_workers=4) as workers:
        rows=list(workers.map(inspect,inventory(),chunksize=4))
    save(OUT/'cases.json',rows)
    groups={k:summary([r for r in rows if r['domain']==k]) for k in ('reserve','frozen','arena')}
    save(OUT/'summary.json',dict(groups=groups,byCohort={c:summary([r for r in rows if r['cohort']==c and
        r['domain']=='reserve']) for c in sorted(set(r['cohort'] for r in rows if r['domain']=='reserve'))},
        cases=sha(OUT/'cases.json'),code=sha(Path(__file__)),protocol=sha(PLAN)))
    print(groups)
