"""When a pawn's empty forward square disappears, does v7 cover both possible occupants?"""
from collections import Counter
from pathlib import Path
import sys

from benchmarks.v7_king_probe.study import ROOT, archive, chess, read, referee, roster

ID='local-v7-pawn-obstruction-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID
PARENT=ROOT/'benchmarks/plans/local-v7-mixed-commit-2026-11-27-v1.json'


def register():
    parent=read(PARENT)
    paths=[b['paths'][0] for b in parent['assignments']]
    pins={str(p.relative_to(ROOT)):archive.digest(p) for p in (Path(__file__).resolve(),PARENT)}
    for rel in paths:
        for file in ('spec.json','replay.json.gz','receipt.json'):
            key=str(Path(rel)/file)
            pins[key]=parent['pins'][key]
    archive.write(PLAN,dict(id=ID,paths=paths,pins=pins,
        rule='All free played moves in the 300 first-twin control games which occupy a previously visible empty forward square of a rival pawn and leave that square hidden. Test alternatives landing a different piece type on the same square. Both decisions must leave the game live and give the defender identical observations and legal menus. Earlier history, elapsed time and rival internal state can be held identical at this fork. Apply its actually recorded reply to every such alternative. Count original immediate wins and new immediate wins separately. For the latter give at most one improved result per attacking seat per game, crediting 1 minus its original game points. This is an optimistic estimate on these exact recorded paths.',
        gate='To justify a dedicated playing rule for this exact trigger require new immediate wins on at least six distinct originally nonwinning attacker seats and at least four potential additional points in the 300 games. Publish even if zero. Preserve the distinct designed bishop-versus-knight example as a conditional case. No game strength follows from holding replies fixed.'))


def forward_pawn(board, target, defender):
    step=8 if defender else -8
    for distance in (1,2):
        origin=target-distance*step
        if not 0<=origin<64 or board.piece_at(origin)!=chess.Piece(chess.PAWN,defender):
            continue
        if distance==1 or (origin//8==(1 if defender else 6) and not board.piece_at(origin+step)):
            return True
    return False


def reply_state(board,move,defender,counts):
    board.push(move)
    key=referee.position_key(board)
    counts[key]+=1
    try:
        if referee.outcome(board,counts):
            return None
        legal=referee.fow_moves(board)
        king=board.king(defender)
        return (referee.observation(board,defender),frozenset(m.uci() for m in legal),
                bool(board.attackers(not defender,king)))
    finally:
        counts[key]-=1
        board.pop()


def fatal(board,move,reply):
    board.push(move)
    board.push(board.parse_uci(reply))
    loses=board.is_attacked_by(board.turn,board.king(not board.turn))
    board.pop()
    board.pop()
    return loses


def analyze(rel):
    path=ROOT/rel
    spec=read(path/'spec.json')
    g=read(path/'replay.json.gz')
    frames=g['frames']
    board=referee.FowBoard()
    counts=Counter([referee.position_key(board)])
    rows=[]
    for ply,after in enumerate(frames[1:],1):
        move=board.parse_uci(after['move'])
        white=board.turn
        defender=not white
        seat='black' if white else 'white'
        square=move.to_square
        if (ply>len(spec['opening']) and ply+1<len(frames)
                and frames[ply-1][seat][square]=='-' and after[seat][square]=='?'
                and forward_pawn(board,square,defender)):
            state=reply_state(board,move,defender,counts)
            assert state and state[0]==after[seat]
            reply=frames[ply+1]['move']
            assert reply in state[1]
            actual=fatal(board,move,reply)
            siblings=[]
            kind=move.promotion or board.piece_type_at(move.from_square)
            for alternative in referee.fow_moves(board):
                if alternative.to_square!=square or (alternative.promotion or board.piece_type_at(alternative.from_square))==kind:
                    continue
                other=reply_state(board,alternative,defender,counts)
                if other and other[:2]==state[:2]:
                    siblings.append(dict(move=alternative.uci(),checks=other[2],beatsReply=fatal(board,alternative,reply)))
            points=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==white)
            rows.append(dict(game=path.name,attacker='white' if white else 'black',points=points,ply=ply,
                             actual=move.uci(),reply=reply,checks=state[2],beatsReply=actual,siblings=siblings))
        board.push(move)
        counts[referee.position_key(board)]+=1
    return rows


def example():
    c=roster('expert')[8]
    board=referee.FowBoard()
    counts=Counter([referee.position_key(board)])
    for f in c['prefix'][1:]:
        board.push(board.parse_uci(f['move']))
        counts[referee.position_key(board)]+=1
    states={a:reply_state(board,board.parse_uci(a),False,counts) for a in ('c3a5','b3a5')}
    assert states['c3a5'][:2]==states['b3a5'][:2] and states['c3a5'][2] and not states['b3a5'][2]
    replies=sorted(states['c3a5'][1])
    loses={a:[r for r in replies if fatal(board,board.parse_uci(a),r)] for a in states}
    ob=c['prefix'][-1]['black']
    change=[(chess.square_name(s),prior,after) for s,(prior,after) in enumerate(zip(ob,states['c3a5'][0]))
            if prior!=after]
    return dict(game=c['id'],ply=c['ply'],actions=list(states),king=chess.square_name(board.king(False)),
                blackViewChanges=change,legal=len(replies),losingReplies=loses)


def run():
    cfg=read(PLAN)
    assert all(archive.digest(ROOT/k)==v for k,v in cfg['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        rows=[r for p in cfg['paths'] for r in analyze(p)]
        hit=[r for r in rows if not r['beatsReply'] and any(a['beatsReply'] for a in r['siblings'])]
        seats={(r['game'],r['attacker']):r['points'] for r in hit}
        nonwins=sum(v<1 for v in seats.values())
        ceiling=sum(1-v for v in seats.values())
        result=dict(games=len(cfg['paths']),obstructions=len(rows),multipleTypes=sum(bool(r['siblings']) for r in rows),
                    originalImmediateWins=sum(r['beatsReply'] for r in rows),newImmediateWins=len(hit),
                    newNonwinningSeats=nonwins,optimisticExtraPoints=ceiling,
                    qualifies=nonwins>=6 and ceiling>=4,example=example(),plan=archive.digest(PLAN))
        archive.write(OUT/'decisions.json',rows)
        archive.write(OUT/'result.json',result)
        print({k:v for k,v in result.items() if k!='example'})
    except BaseException as e:
        archive.write(OUT/'failure.json',dict(error=repr(e)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit('use register or no arguments')
