"""Keep post-decision true-board grades outside the worker's private input."""
import ast
from collections import Counter
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[4]/'vendor/mit-starter'))
import referee

def pack(source,out):
    sha=hashlib.sha256(source.read_bytes()).hexdigest()
    if sha!='a3e2156fde15f9f813754807ab93fe6b53e10be28ac0294a687f57b4768d86db':
        raise ValueError('Source archive mismatch')
    files={n:(HERE/n).read_bytes() for n in ['protocol.json','run.py','decision.py','install.py']}
    files['parity.py']=(HERE.parent/'ray_lookup/parity.py').read_bytes()
    for n in ('field.py','trap_study.py','trap-protocol.json'):
        files['lane_tools/'+n]=(HERE.parents[1]/n).read_bytes()
    for n,b in files.items():
        if n.endswith('.py'):ast.parse(b,filename=n)
    truth={}
    with tarfile.open(source) as tar:
        for pair in [24,*range(36,42)]:
            for color in ('white','black'):
                name=f'A3-{pair:03d}-{color}'
                raw=tar.extractfile(name+'.json.gz').read()
                game=json.loads(gzip.decompress(raw)); frames=game['frames'];side=int(color=='black')
                if game[color]!='A3' or game['timeControl']!={'baseSeconds':180,'incrementSeconds':2}:raise ValueError(name)
                board=referee.FowBoard(); reps=Counter({referee.position_key(board):1})
                turns=[];lines=[];last=0
                for ply in range(len(frames)-1):
                    move=referee.chess.Move.from_uci(frames[ply+1]['move'])
                    if ply%2==side:
                        views=[f[color] for f in frames[last:ply+1]];last=ply+1
                        if frames[ply][color]!=referee.observation(board,board.turn) or len(views) not in (1,2):
                            raise ValueError(('Observation mismatch',name,ply))
                        turns.append(dict(views=views,own=move.uci(),bank=frames[ply]['clocks'][side]))
                        lines.extend('O '+v for v in views);lines.append('A '+move.uci())
                        if pair==24 and len(turns)==3:
                            files['parity/'+name+'.txt']=('\n'.join(lines)+'\n').encode();break
                        if len(turns)==35 or ply+2>=len(frames)-1:
                            legal={};us=board.turn
                            for action in referee.fow_moves(board):
                                board.push(action);key=referee.position_key(board);reps[key]+=1
                                result=referee.outcome(board,reps)
                                legal[action.uci()]=bool(result and result[1]=='King capturable' and
                                    result[0]==('0-1' if us else '1-0'))
                                reps[key]-=1;board.pop()
                            truth[name]=legal
                            files['cases/'+name+'.json']=json.dumps(dict(pair=pair,color=color,turns=turns,
                                sourceSha=hashlib.sha256(raw).hexdigest())).encode()
                            break
                    if move not in referee.fow_moves(board):raise ValueError(('Recorded move is illegal',name,ply))
                    board.push(move);reps[referee.position_key(board)]+=1
    if len(truth)!=12:raise ValueError(('Incomplete diagnostic panel',list(truth)))
    files['referee-audit.json']=json.dumps(truth,sort_keys=True).encode()
    files['inputs.json']=json.dumps({n:hashlib.sha256(b).hexdigest() for n,b in files.items()},sort_keys=True).encode()
    with out.open('xb') as output,tarfile.open(fileobj=output,mode='w:gz') as tar:
        for n,data in sorted(files.items()):
            item=tarfile.TarInfo(n);item.size=len(data);tar.addfile(item,io.BytesIO(data))
    print(hashlib.sha256(out.read_bytes()).hexdigest())

if __name__=='__main__':pack(*map(Path,sys.argv[1:]))
