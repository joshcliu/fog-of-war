"""Check whether a visible even exchange preceded a futile king rescue."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys
import tarfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'material_concession'))
from exchange import chess,referee,VALUE,PrivateView


def measure(game,color,name,cutoff):
    white=color=='white'
    board=referee.FowBoard()
    enemy_lower=39
    first={}
    frames=game['frames']
    for n,frame in enumerate(frames[:-1]):
        move=board.parse_uci(frames[n+1]['move'])
        if board.turn==white:
            view=frame[color]
            if referee.observation(board,white)!=view: raise ValueError(('Bad POV',name,n))
            private=PrivateView(view,white)
            ours=private.known.occupied_co[white]
            own_material=sum(VALUE[p.piece_type] for p in private.known.piece_map().values() if p.color==white)
            actual_enemy=sum(VALUE[p.piece_type] for p in board.piece_map().values() if p.color!=white)
            if actual_enemy<enemy_lower: raise ValueError(('Private inventory is not a bound',name,n))
            if view[move.to_square]=='?': raise ValueError(('Unknown destination',name,n))
            source=private.known.piece_at(move.from_square)
            victim=private.known.piece_at(move.to_square)
            if (0<(ours & ~(private.known.kings|private.known.pawns)).bit_count()<=2 and
                own_material+3<=enemy_lower and victim and VALUE[source.piece_type]>=3 and
                VALUE[source.piece_type]==VALUE[victim.piece_type]):
                visible_board=referee.FowBoard(None)
                visible_board.set_piece_map(private.known.piece_map())
                visible_board.turn=white
                quiet={m for m in referee.fow_moves(visible_board) if view[m.to_square]=='-' and not m.promotion
                       and not (chess.between(m.from_square,m.to_square)&private.unknown)
                       and not visible_board.is_capture(m)}
                referee_quiet={m for m in referee.fow_moves(board) if not board.is_capture(m) and not m.promotion
                               and not board.is_castling(m)}
                if quiet!=referee_quiet: raise ValueError(('Private quiet menu mismatch',name,n))
                if quiet:
                    # Construct occupancy using only what the player can see.
                    # Moving onto a captured piece replaces the occupancy of that square.
                    occ=(private.known.occupied | private.unknown) & ~chess.BB_SQUARES[move.from_square]
                    defend=private.known.attackers_mask(not white,move.to_square,occ)
                    nxt=frames[n+2]['move'] if n+2<len(frames) else None
                    info=dict(ply=n,action=move.uci(),ownMaterial=own_material,enemyLower=enemy_lower,
                              quietAlternatives=len(quiet),revealedDefenders=[chess.square_name(s) for s in chess.scan_forward(defend)],
                              privateView=view,actualRecapture=bool(nxt and chess.Move.from_uci(nxt).to_square==move.to_square),
                              beforeFirstRescue=cutoff is not None and n<cutoff)
                    first.setdefault('any',info)
                    if defend:first.setdefault('defended',info)
            if victim: enemy_lower-=VALUE[victim.piece_type]
            elif source.piece_type==chess.PAWN and move.from_square%8!=move.to_square%8:
                enemy_lower-=1
        board.push(move)
    return first


def audit(archive,rescues):
    with tarfile.open(archive) as tar:
        records=[]
        for p in sorted(tar.getnames()):
            if not p.endswith('.row.json'):continue
            row=json.load(tar.extractfile(p))
            op=p.split('/')[1]
            game=json.loads(gzip.decompress(tar.extractfile(p.removesuffix('.row.json')+'.json.gz').read()))
            key=(op,row['pair'],row['color'])
            first=measure(game,row['color'],p,rescues.get(key) if row['arm']=='s1' else None)
            records.append(dict(op=op,arm=row['arm'],pair=row['pair'],color=row['color'],points=row['points'],events=first))
    if len(records)!=144:raise ValueError('Incomplete study')
    stats=defaultdict(Counter)
    for r in records:
        group=stats[r['op']+'/'+r['arm']]
        group['games']+=1
        for event,v in r['events'].items():
            group[event]+=1
            group[event+'Nonwins']+=r['points']<1
            group[event+'Recaptured']+=v['actualRecapture']
            group[event+'BeforeRescue']+=v['beforeFirstRescue']
    a,b=stats['v10-rc19/s1'],stats['v10-rc19/rc13']
    return dict(passed=a['defendedNonwins']+b['defendedNonwins']>=5 and a['defendedBeforeRescue']>=2,
                panels=stats,games=records)


if __name__=='__main__':
    path=Path(sys.argv[1])
    trigger=json.loads((path/'trigger-audit.json').read_text())['triggers']
    cutoffs={}
    for r in trigger:
        if r['immediatelyFatal']==[True,False]:
            cutoffs.setdefault((r['opponent'],r['pair'],r['color']),r['ply'])
    result=audit(path/'completed-screen.tgz',cutoffs)
    with (path/'early-trades.json').open('x') as f:json.dump(result,f,indent=2)
    print(result['passed'],dict(result['panels']))
