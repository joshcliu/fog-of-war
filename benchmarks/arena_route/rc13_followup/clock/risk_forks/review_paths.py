"""Verify the first two forks with different terminal scores, retaining both POVs."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0,str(Path(__file__).resolve().parents[5]/'vendor/mit-starter'))
import referee
import chess


def unpack(tar,name):
    return json.loads(gzip.decompress(tar.extractfile(name).read()))


def check_frame(board,frame):
    for color,side in (('white',True),('black',False)):
        if referee.observation(board,side)!=frame[color]:
            raise ValueError(('Observation mismatch',frame['ply'],color))
    diagram=''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
    if frame['board']!=diagram or frame['ply']!=len(board.move_stack):
        raise ValueError(('Board mismatch',frame['ply']))


def grade(source,out):
    examples={}
    with tarfile.open(source) as tar:
        rows=list(map(json.loads,tar.extractfile('closed.jsonl')))
        deltas=[]
        for r in rows:
            if not r['forked']:continue
            win='1-0' if r['color']=='white' else '0-1'
            pts=lambda arm: {win:1,'1/2-1/2':.5}.get(r['endings'][arm]['result'],0)
            deltas.append(pts('alternative')-pts('stock'))
            if deltas[-1]==0:continue
            folder=f"starts/{r['pair']:03d}-{r['color']}/"
            if folder+'prefix.json.gz' not in tar.getnames():continue
            prefix=unpack(tar,folder+'prefix.json.gz')
            board=referee.FowBoard()
            seen=Counter()
            for frame in prefix['frames']:
                if frame['move']:board.push_uci(frame['move'])
                check_frame(board,frame)
                seen[referee.position_key(board)]+=1
            if referee.outcome(board,seen) is not None:raise ValueError('Prefix already terminal')
            value={'risks':r['risks'],'bank':r['clocks'][0 if r['color']=='white' else 1],'ply':r['ply'],'line':{}}
            branches={a:unpack(tar,folder+a+'.json.gz') for a in ('stock','alternative')}
            if branches['stock']['signatures']!=branches['alternative']['signatures']:raise ValueError('Worker signature mismatch')
            for arm,branch in branches.items():
                if branch['clocks']!=r['clocks']:raise ValueError('Branch bank mismatch')
                cur=board.copy();rep=seen.copy();events=[];attacker_turns=[]
                for frame in branch['frames']:
                    if referee.outcome(cur,rep) is not None:raise ValueError('Play continued after terminal')
                    m=chess.Move.from_uci(frame['move']);piece=cur.piece_at(m.from_square).symbol()
                    captured=cur.piece_at(m.to_square)
                    if cur.is_en_passant(m):captured=chess.Piece(chess.PAWN,not cur.turn)
                    cur.push_uci(frame['move']); check_frame(cur,frame)
                    rep[referee.position_key(cur)]+=1
                    if captured or m.promotion:events.append([frame['ply'],piece,frame['move'],captured.symbol() if captured else None])
                    if frame is branch['frames'][0]:
                        capturable=cur.is_attacked_by(cur.turn,cur.king(not cur.turn))
                        sq=cur.attacks(m.to_square)
                        for target in sq:
                            p=cur.piece_at(target)
                            if p and p.color==cur.turn:attacker_turns.append([chess.square_name(target),p.symbol(),frame[r['color']][target]!='?'])
                ending=referee.outcome(cur,rep)
                if ending!=(r['endings'][arm]['result'],r['endings'][arm]['reason']):raise ValueError('Terminal mismatch')
                value['line'][arm]=dict(move=branch['move'],piece=board.piece_at(chess.Move.from_uci(branch['move']).from_square).symbol(),
                    immediatelyLost=capturable,targetsOfMovedPiece=attacker_turns,ending=ending,finalPly=branch['frames'][-1]['ply'],capturesOrPromotions=events)
            examples[folder]=value
    result=dict(entrantsAtFetch=len(rows),forks=len(deltas),gains=sum(d>0 for d in deltas),costs=sum(d<0 for d in deltas),
        ties=deltas.count(0),netPoints=sum(deltas),examples=examples,archiveSha256=hashlib.sha256(source.read_bytes()).hexdigest())
    with out.open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps(result))
if __name__=='__main__':grade(Path(sys.argv[1]),Path(sys.argv[2]))
