"""Audit, after play, the last chance to avoid a third repetition on the actual board."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'vendor/mit-starter'))
import referee


def safe_to_continue(board, history, action, us):
    losing_result='0-1' if us else '1-0'
    board.push(action)
    key=referee.position_key(board)
    history[key]+=1
    try:
        result=referee.outcome(board,history)
        if result:
            return result[0] not in ('1/2-1/2',losing_result)
        for reply in referee.fow_moves(board):
            board.push(reply)
            rkey=referee.position_key(board)
            history[rkey]+=1
            result=referee.outcome(board,history)
            history[rkey]-=1
            board.pop()
            if result and result[0] in ('1/2-1/2',losing_result):
                return False
        return True
    finally:
        history[key]-=1
        board.pop()


def review(game, color):
    us=(color=='white')
    board=referee.FowBoard()
    history=Counter({referee.position_key(board):1})
    frames=game['frames']
    last=len(frames)-2
    if last%2!=int(not us):
        last-=1
    result=None
    for ply,frame in enumerate(frames[1:]):
        before=frames[ply]
        if referee.make_frame(board,before['clocks'],before['move'])!=before:
            raise ValueError('Archive frame mismatch')
        move=referee.chess.Move.from_uci(frame['move'])
        legal=referee.fow_moves(board)
        if move not in legal:raise ValueError('Illegal archived move')
        if ply==last:
            material=sum(v*(len(board.pieces(kind,us))-len(board.pieces(kind,not us)))
                         for kind,v in enumerate((0,1,3,3,5,9,0)) if kind)
            safe=[m.uci() for m in legal if m!=move and safe_to_continue(board,history,m,us)]
            result=dict(ownMove=1+ply//2,material=material,played=move.uci(),alternatives=safe,
                        candidateClosed=ply==len(frames)-2,bank=before['clocks'][int(not us)])
        board.push(move)
        history[referee.position_key(board)]+=1
    if referee.outcome(board,history)!=('1/2-1/2','Threefold repetition'):
        raise ValueError('Archive ending mismatch')
    return result


def main(paths):
    cases={}
    summaries=defaultdict(Counter)
    seen=set()
    for path in paths:
        with tarfile.open(path) as archive:
            for member in archive:
                if not member.isfile() or not member.name.endswith('.json.gz'):continue
                name=Path(member.name)
                other=name.parts[0].split('-')[-1] if len(name.parts)>1 else 'v10'
                slot=name.name.split('.')[0]
                if not slot.startswith('A3-'):continue
                key=other+'/'+slot
                if key in seen:raise ValueError(key)
                seen.add(key)
                g=json.loads(gzip.decompress(archive.extractfile(member).read()))
                color=slot.split('-')[-1]
                stat=summaries[other]
                ownwin='1-0' if color=='white' else '0-1'
                stat['games']+=1
                stat['wins']+=int(g['result']==ownwin)
                stat['draws']+=int(g['result']=='1/2-1/2')
                if g['reason']!='Threefold repetition':continue
                stat['threefold']+=1
                data=review(g,color)
                cases[key]=data
                bucket='ahead' if data['material']>=3 else 'behind' if data['material']<=-3 else 'level'
                stat[bucket]+=1
                stat['closedByCandidate']+=int(data['candidateClosed'])
                if data['alternatives']:
                    stat['canContinue']+=1
                    stat['canContinue_'+bucket]+=1
    assert {k:v['games'] for k,v in summaries.items()}=={'v10':200,'v9':100,'v8':100}
    return dict(archiveSHA256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
                groups=summaries,cases=cases,
                qualifiesForPrivateTest=summaries['v10']['canContinue_level']+summaries['v10']['canContinue_ahead']>=20)


if __name__=='__main__':
    print(json.dumps(main(list(map(Path,sys.argv[1:]))),indent=2))
