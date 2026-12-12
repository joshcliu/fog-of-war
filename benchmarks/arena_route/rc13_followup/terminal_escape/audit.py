"""Exact post-game counterfactual king safety using course rules and repetition history."""
from collections import Counter,defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'vendor/mit-starter'))
import referee

def analyze(board,counts,side):
    lost='0-1' if side else '1-0'
    def push(move):
        board.push(move)
        key=referee.position_key(board)
        counts[key]+=1
        return key,referee.outcome(board,counts)
    def pop(key):
        counts[key]-=1
        board.pop()
    def isloss(end):
        return end is not None and end[0]==lost
    answers={}
    for ours in referee.fow_moves(board):
        k,outcome=push(ours)
        rec=dict(immediate=not isloss(outcome),forcing=None,defenses={})
        if outcome is None:
            for their in referee.fow_moves(board):
                l,outcome2=push(their)
                answer=None
                if outcome2 is None:
                    for response in referee.fow_moves(board):
                        m,outcome3=push(response)
                        pop(m)
                        if not isloss(outcome3):
                            answer=response.uci()
                            break
                elif not isloss(outcome2):
                    answer=outcome2[0]+' '+outcome2[1]
                pop(l)
                if answer is None:
                    rec['forcing']=their.uci()
                    break
                rec['defenses'][their.uci()]=answer
        pop(k)
        if rec['forcing']:rec['defenses']={}
        answers[ours.uci()]=rec
    return answers

def run(archives,out):
    groups=defaultdict(Counter); seen=set(); matches={}
    for source in archives:
        with tarfile.open(source) as tar:
            for entry in tar:
                if not entry.isfile() or not entry.name.endswith('.json.gz'):continue
                path=Path(entry.name)
                arm,pair,seat=path.name.split('.')[0].split('-')
                opponent='v10' if len(path.parts)==1 else path.parts[0].split('-')[-1]
                name='/'.join([arm,opponent,pair,seat]);group=arm+'/'+opponent
                if name in seen:raise ValueError(('Duplicate replay',name))
                seen.add(name)
                g=json.loads(gzip.decompress(tar.extractfile(entry).read()))
                s=groups[group];s['games']+=1;side=seat=='white';loss='0-1' if side else '1-0'
                if g[seat]!=arm or g['timeControl']!={'baseSeconds':180,'incrementSeconds':2}:raise ValueError(name)
                if g['result']!=loss:continue
                s['losses']+=1
                frames=g['frames']
                if g['reason']!='King capturable' or ((len(frames)-2)%2==0)!=side:continue
                board=referee.FowBoard();counts=Counter({referee.position_key(board):1})
                if len(frames)+2>=1000:raise ValueError('Verify proximity to move limit before grading')
                for f in frames[1:-1]:
                    board.push_uci(f['move']);counts[referee.position_key(board)]+=1
                if board.turn!=side or referee.observation(board,side)!=frames[-2][seat] or referee.outcome(board,counts):
                    raise ValueError(('Invalid starting position',name))
                answers=analyze(board,counts,side);played=frames[-1]['move']
                board.push_uci(played);counts[referee.position_key(board)]+=1
                if referee.outcome(board,counts)!=(loss,g['reason']) or answers[played]['immediate']:
                    raise ValueError(('Terminal mismatch',name))
                first=sum(v['immediate'] for v in answers.values())
                survives=sum(v['immediate'] and v['forcing'] is None for v in answers.values())
                s['terminal']+=1;s['immediate']+=first>0
                if first:s[['forced','one','multiple'][min(2,survives)]]+=1
                matches[name]=dict(played=played,immediate=first,survives=survives,actions=answers)
    if len(seen)!=800 or len(groups)!=6:raise ValueError('Incomplete panel')
    result=dict(summary=groups,matches=matches,sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in archives})
    with out.open('xb') as f:f.write(gzip.compress(json.dumps(result,separators=(',',':')).encode(),mtime=0))
    print(json.dumps(groups))

if __name__=='__main__':run(list(map(Path,sys.argv[1:-1])),Path(sys.argv[-1]))
