"""Grade material offers and their realized replies, using the referee after each recorded action."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'vendor/mit-starter'))
import referee

chess = referee.chess
VALUE = (0,1,3,3,5,9,0)


def margin(placement, white):
    net=sum((1 if c.isupper() else -1)*VALUE[chess.PIECE_SYMBOLS.index(c.lower())]
            for c in placement if c.isalpha())
    return net if white else -net


def offers(board, target, view, previous):
    defender=board.turn
    victim=board.piece_type_at(target)
    if victim is None or victim==chess.KING or board.color_at(target)==defender:
        return {}
    for side in (True,False):
        king=board.king(side)
        if king is None or board.is_attacked_by(not side,king):
            return {}
    replies={}
    for move in list(board.generate_pseudo_legal_moves(to_mask=chess.BB_SQUARES[target])):
        kind=move.promotion or board.piece_type_at(move.from_square)
        if kind==chess.KING or VALUE[kind]-VALUE[victim]<3 or board.is_en_passant(move):
            continue
        board.push(move)
        safe={}
        if not board.is_attacked_by(not defender,board.king(defender)):
            for retake in list(board.generate_pseudo_legal_moves(to_mask=chess.BB_SQUARES[target])):
                source=retake.from_square
                piece=board.piece_at(source).symbol()
                board.push(retake)
                good=not board.is_attacked_by(defender,board.king(not defender))
                board.pop()
                if good:
                    safe[retake.uci()]=dict(hidden=view[source]=='?',previouslySeen=previous is not None and previous[source]==piece)
        board.pop()
        if safe:
            replies[move.uci()]=dict(hidden=all(v['hidden'] for v in safe.values()),
                                     previouslySeen=any(v['previouslySeen'] for v in safe.values()),
                                     safeRecaptures=sorted(safe))
    return replies


def group(replies):
    kinds={v['hidden'] for v in replies.values()}
    return 'mixed' if len(kinds)>1 else 'hidden' if True in kinds else 'visible'


def census(board):
    n=0
    found=[]
    for move in referee.fow_moves(board):
        board.push(move)
        defender=board.turn
        opts=offers(board,move.to_square,referee.observation(board,defender),None)
        board.pop()
        n+=1
        if opts and group(opts)=='hidden':
            found.append(move.uci())
    return dict(legal=n,offers=found)


def audit_game(game, color, landmark):
    us=color=='white'
    enemy='black' if us else 'white'
    game_board=referee.FowBoard()
    frames=game['frames']
    found=[]
    at25=None
    for ply,f in enumerate(frames):
        if referee.make_frame(game_board,f['clocks'],f['move'])!=f:
            raise ValueError(('Referee frame mismatch',game['id'],ply))
        if ply+1>=len(frames):
            break
        uci=frames[ply+1]['move']
        move=chess.Move.from_uci(uci)
        if move not in referee.fow_moves(game_board):
            raise ValueError(('Illegal recorded move',game['id'],ply,uci))
        mover=game_board.turn
        if landmark and mover==us and ply//2+1==25:
            at25=census(game_board)
            at25['played']=uci in at25['offers']
        was_capture=game_board.is_capture(move)
        game_board.push(move)
        if mover!=us or ply+2>=len(frames):
            continue
        current=frames[ply+1]
        options=offers(game_board,move.to_square,current[enemy],frames[ply-1][enemy] if ply else None)
        if not options:
            continue
        response=frames[ply+2]['move']
        take=options.get(response)
        retake=bool(take and ply+3<len(frames) and frames[ply+3]['move'] in take['safeRecaptures'])
        retained=None
        if retake and ply+4<len(frames):
            retained=margin(frames[ply+4]['board'],us)-margin(current['board'],us)
        found.append(dict(ply=ply,move=uci,group=group(options),wasCapture=was_capture,
                          options=options,response=response,taken=bool(take),recaptured=retake,retained=retained))
    return found,at25


def sources(paths, arena):
    for path in paths:
        with tarfile.open(path) as tar:
            for m in tar:
                if not m.isfile() or not m.name.endswith('.json.gz'):
                    continue
                p=Path(m.name)
                src=p.parts[0] if len(p.parts)>1 else 'attack-confirm-v10'
                if not src.startswith(('attack-confirm-','v11rc7-confirm-')):
                    continue
                panel=('A3-' if src.startswith('attack-') else 'RC7-')+src.rsplit('-',1)[1]
                game=json.loads(gzip.decompress(tar.extractfile(m).read()))
                yield panel,p.name.split('.')[0],p.name.split('-')[-1].split('.')[0],game
    with gzip.open(arena,'rt') as f:
        for line in f:
            game=json.loads(line)
            for color,team in game['players'].items():
                if team['name']=='Fogitos' and team['version']==10:
                    yield 'arena-v10',game['id'],'black' if color=='white' else 'white',game


def main(paths, arena):
    starts=Counter()
    cases={}
    bounds={}
    turns25={}
    totals=defaultdict(lambda:defaultdict(Counter))
    seats=defaultdict(lambda:defaultdict(lambda:defaultdict(Counter)))
    seen=set()
    for panel,slot,color,game in sources(paths,arena):
        key=panel+'/'+slot
        if key in seen:
            raise ValueError(('Duplicate game',key))
        seen.add(key)
        starts[panel]+=1
        items,landmark=audit_game(game,color,panel=='A3-v10')
        if landmark is not None:
            turns25[key]=landmark
        if items:
            cases[key]=items
            bounds[key]={'firstPly':items[0]['ply'],'lastPly':items[-1]['ply']}
        groups=set()
        for item in items:
            g=item['group']
            r=Counter(turns=1,legalOffers=len(item['options']),takes=int(item['taken']),
                      recaptures=int(item['recaptured']),retained=int((item['retained'] or 0)>=3),
                      censoredAfterRecapture=int(item['recaptured'] and item['retained'] is None),
                      offeredMoveWasCapture=int(item['wasCapture']),
                      priorSighted=int(any(opt['previouslySeen'] for opt in item['options'].values())))
            if g not in groups:
                r['games']=1
                groups.add(g)
            totals[panel][g].update(r)
            seats[panel][color][g].update(r)
    if sum(starts.values())!=815 or starts['arena-v10']!=70 or starts['A3-v10']!=200:
        raise ValueError(('Incomplete archive',starts))
    a=totals['A3-v10']['hidden']
    allowed=sum(bool(v['offers']) for v in turns25.values())
    passed=(a['turns']>=20 and a['takes']>=8 and a['retained']*2>=a['takes'] and
            totals['RC7-v10']['hidden']['retained']>=4 and allowed>=.10*len(turns25) and
            sum(totals[p]['hidden']['retained'] for p in ('A3-v9','A3-v8'))>=3)
    return dict(advance=passed,starts=starts,counts=totals,bySeat=seats,
                landmark=dict(eligible=len(turns25),opportunity=allowed,played=sum(v['played'] for v in turns25.values())),
                landmarkCases=turns25,cases=cases,firstLast=bounds,hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [*paths,arena]})


if __name__=='__main__':
    print(json.dumps(main(list(map(Path,sys.argv[1:-1])),Path(sys.argv[-1])),separators=(',',':')))
