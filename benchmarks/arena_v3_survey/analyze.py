"""Post-decision referee audit of every game in the fixed v3 arena survey.

Truth is used only to explain completed games, never to choose bot actions.
Safe alternatives below mean safe for one ply in truth, not knowably safe.
"""
import collections
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, observation, fow_moves, position_key, outcome

OUT = ROOT/'results/arena-fogitos-v3-monitor'
VALUES = {'p':1,'n':3,'b':3,'r':5,'q':9,'k':0}

def quantiles(values):
    values = sorted(values)
    if not values:
        return None
    def q(p):
        x = (len(values)-1)*p
        return values[int(x)] + (values[min(int(x)+1,len(values)-1)]-values[int(x)])*(x-int(x))
    return dict(n=len(values), minimum=values[0], median=q(.5), p90=q(.9), p95=q(.95), maximum=values[-1], mean=statistics.mean(values))

def material(board, side):
    return sum(VALUES[p.symbol().lower()]*(1 if p.color==side else -1) for p in board.piece_map().values())

def decision_audit(board, obs, move, side, ply):
    legal = fow_moves(board)
    safe = []
    for candidate in legal:
        nxt = board.copy(stack=False)
        nxt.push(candidate)
        k = nxt.king(side)
        if k is not None and not nxt.is_attacked_by(not side,k):
            safe.append(candidate.uci())
    nxt = board.copy(stack=False)
    nxt.push(move)
    king = nxt.king(side)
    attacks = []
    if king is not None:
        for square in nxt.attackers(not side,king):
            piece = nxt.piece_at(square)
            visible = obs[square] == piece.symbol()
            path = list(chess.SquareSet(chess.between(square,king))) if piece.piece_type in (chess.BISHOP,chess.ROOK,chess.QUEEN) else []
            known_clear = all(s == move.from_square or obs[s] == '-' for s in path)
            attacks.append(dict(square=chess.square_name(square), piece=piece.symbol(),
                visibleBeforeMove=visible, knownAttackBeforeMove=visible and known_clear))
    return dict(ply=ply, move=move.uci(), material=material(board,side),
        king=chess.square_name(board.king(side)),
        inCheckInTruth=board.is_attacked_by(not side,board.king(side)),
        trueSafeActions=safe, legalCount=len(legal), attackersAfterMove=attacks,
        visibleSquares=64-obs.count('?'), privateObservation=obs,
        fen=board.fen(en_passant='xfen'))

def main():
    selection = json.loads((OUT/'survey-selection-2026-11-05.json').read_text())
    summaries=[]
    timings=[]
    init_times=[]
    clock_errors=[]
    matches=0
    for g in selection['games']:
        gid=g['id']
        r=json.loads((OUT/'replays'/f'{gid}.json').read_text())
        d=json.loads((OUT/'diagnostics'/f'{gid}.json').read_text())
        side = g['white']=='Fogitos'
        color = 'white' if side else 'black'
        ix=0 if side else 1
        score=.5 if g['result']=='1/2-1/2' else float(g['result']==('1-0' if side else '0-1'))
        b=FowBoard()
        rep=collections.Counter({position_key(b):1})
        recent=[]
        own_moves=[]
        mat=[]
        pergame_times=[]
        for i,f in enumerate(r['frames']):
            if i:
                assert outcome(b,rep) is None, (gid,i,'premature terminal')
                move=chess.Move.from_uci(f['move'])
                assert move in fow_moves(b),(gid,i,'illegal')
                if b.turn == side:
                    own_moves.append(move.uci())
                    if score==0 and i>=len(r['frames'])-12:
                        recent.append(decision_audit(b,r['frames'][i-1][color],move,side,i-1))
                    elapsed=r['frames'][i-1]['clocks'][ix]+2.-f['clocks'][ix]
                    pergame_times.append(elapsed)
                    timings.append(dict(game=gid,color=color,result=score,seconds=elapsed,
                        ply=i-1,clock=r['frames'][i-1]['clocks'][ix]))
                    if elapsed < -.002:
                        clock_errors.append((gid,i,elapsed))
                else:
                    assert abs(f['clocks'][ix]-r['frames'][i-1]['clocks'][ix])<.00001,(gid,i,'inactive clock changed')
                b.push(move)
                rep[position_key(b)]+=1
            assert f['ply']==i
            assert ''.join(b.piece_at(s).symbol() if b.piece_at(s) else '-' for s in range(64))==f['board'],(gid,i,'board')
            for c,bs in [('white',True),('black',False)]:
                assert observation(b,bs)==f[c],(gid,i,c,'observation')
                matches+=1
            mat.append(material(b,side))
        if g['reason'] in ('King capturable','Threefold repetition','50-move rule'):
            assert outcome(b,rep)==(g['result'],g['reason']),(gid,'terminal')
        assert r['timeControl']==dict(baseSeconds=180,incrementSeconds=2),(gid,'clock setting')
        events=d.get('protocol',{}).get('events',[])
        headers=[e for e in events if e['side']==color and e['direction']=='input' and e['text'] in ('w 180 2','b 180 2')]
        ready=[e for e in events if e['side']==color and e['direction']=='output' and e['text']=='ready']
        if headers and ready:
            init_times.append((ready[0]['atMs']-headers[0]['atMs'])/1000)
        summaries.append(dict(game=gid,color=color,score=score,
            opponent=g['black'] if side else g['white'],opponentVersion=g['blackVersion'] if side else g['whiteVersion'],
            createdAt=g['createdAt'],reason=g['reason'],plies=g['plies'],
            finalClock=r['frames'][-1]['clocks'][ix],material=mat[-1],minimumMaterial=min(mat),
            maximumMaterial=max(mat),firstOwnMoves=own_moves[:6],lastOwnMoves=own_moves[-8:],
            moveSeconds=quantiles(pergame_times),reports=d['reports'],warnings=d.get('warnings',[]),
            protocolTruncated=d.get('protocol',{}).get('truncated'),
            lastDecisions=recent))
    def tally(gs):
        return dict(games=len(gs),wins=sum(g['score']==1 for g in gs),draws=sum(g['score']==.5 for g in gs),losses=sum(g['score']==0 for g in gs),points=sum(g['score'] for g in gs))
    opponents=collections.defaultdict(list)
    for g in summaries:
        opponents[(g['opponent'],g['opponentVersion'])].append(g)
    losses=[g for g in summaries if g['score']==0 and g['reason']=='King capturable']
    finals=[g['lastDecisions'][-1] for g in losses]
    no_safe=[g['game'] for g in losses if not g['lastDecisions'][-1]['trueSafeActions']]
    visible=[g['game'] for g in losses if any(a['knownAttackBeforeMove'] for a in g['lastDecisions'][-1]['attackersAfterMove'])]
    avoidable_visible=[g['game'] for g in losses if g['game'] in visible and g['game'] not in no_safe]
    report=dict(scope=selection['scope'],counts=tally(summaries),
        rulesAudit=dict(games=len(summaries),privateObservationsChecked=matches,boardsAndLegalMovesMatch=True,normalTerminalOutcomesMatch=True,clockSettingsMatch=True,clockErrors=clock_errors),
        byColor={c:tally([g for g in summaries if g['color']==c]) for c in ('white','black')},
        byOpponent=[dict(opponent=k[0],version=k[1],**tally(v)) for k,v in sorted(opponents.items())],
        moveSeconds=quantiles([t['seconds'] for t in timings]),
        lossMoveSeconds=quantiles([t['seconds'] for t in timings if t['result']==0]),
        winMoveSeconds=quantiles([t['seconds'] for t in timings if t['result']==1]),
        startupSeconds=quantiles(init_times),
        lossFinalClock=quantiles([g['finalClock'] for g in summaries if g['score']==0]),
        kingCaptureLosses=len(losses),finalNoSafeAction=no_safe,
        finalKnownAttack=visible,finalKnownAttackWithTrueSafeAlternative=avoidable_visible,
        lostWithin20Plies=[g['game'] for g in losses if g['plies']<=20],
        lostWithin40Plies=[g['game'] for g in losses if g['plies']<=40],
        normalLossFinalMaterial=quantiles([g['material'] for g in losses]),
        games=summaries,
        limitations=['Arena opponents/schedule are not a controlled strength test.',
          'True-safe alternatives are retrospective one-ply audits, not knowably safe strategies or proof of a winning continuation.',
          'Public protocol lacks production search roots, belief coverage, emergency labels, and search throughput.'])
    target=OUT/'survey-analysis-2026-11-05.json'
    target.write_text(json.dumps(report,indent=2)+'\n')
    (OUT/'survey-move-times-2026-11-05.json').write_text(json.dumps(timings)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('games','byOpponent')},indent=2))
    for g in report['byOpponent']:
        print(g)

if __name__=='__main__':
    main()
