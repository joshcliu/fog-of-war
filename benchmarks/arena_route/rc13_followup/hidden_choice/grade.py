"""Independently verify hidden-move attack certificates on the course referee."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]/'vendor/mit-starter'))
import referee
import chess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(board, counts, action):
    child=board.copy(stack=False)
    child.push_uci(action)
    after=counts.copy()
    after[referee.position_key(child)]+=1
    if referee.outcome(child, after) is not None:raise ValueError('Terminal attack')
    replies=referee.fow_moves(child)
    safe=[]
    loss='0-1' if child.turn else '1-0'
    for move in replies:
        child.push(move)
        key=referee.position_key(child)
        after[key]+=1
        end=referee.outcome(child,after)
        after[key]-=1
        child.pop()
        if end!=(loss,'King capturable'):safe.append(move.uci())
    return dict(view=referee.observation(child,child.turn),menu=sorted(m.uci() for m in replies),
                safe=sorted(safe),attacked=child.is_attacked_by(not child.turn,child.king(child.turn)))


def run(probe,output,paths):
    wanted=json.loads((HERE.parent/'incoming_attack/protocol.json').read_text())['sources']
    if {p.name:sha(p) for p in paths}!=wanted:raise ValueError('Archive mismatch')
    data={};wire=[];totals=defaultdict(Counter)
    for path in paths:
        with tarfile.open(path) as tar:
            for m in tar:
                if not m.isfile() or not m.name.endswith('.json.gz'):continue
                entry=Path(m.name)
                arm,pair,seat=entry.name.split('.')[0].split('-')
                panel=arm+'-'+(entry.parts[0].split('-')[-1] if len(entry.parts)>1 else 'v10')
                key='/'.join([panel,pair,seat])
                g=json.loads(gzip.decompress(tar.extractfile(m).read()))
                if key in data or g[seat]!=arm or g['result'] not in ('1-0','0-1','1/2-1/2'):raise ValueError(key)
                if g['timeControl']!={'baseSeconds':180,'incrementSeconds':2}:raise ValueError(key)
                if len(g['frames'])+1>=1000:raise ValueError('Move limit needs explicit handling')
                totals[panel]['games']+=1
                totals[panel]['nonwins']+=g['result']!=('1-0' if seat=='white' else '0-1')
                totals[panel]['decisions']+=sum(f['ply']%2==int(seat=='black') for f in g['frames'][:-1])
                data[key]=g
                wire.append(f"{key} {int(seat=='white')}")
                wire.extend(' '.join((a['white'],a['black'],b['move'])) for a,b in zip(g['frames'],g['frames'][1:]))
                wire.append('END')
    if len(data)!=800 or len(totals)!=6:raise ValueError('Incomplete population')
    proc=subprocess.run([probe],input='\n'.join(wire)+'\n',text=True,stdout=subprocess.PIPE,check=True)
    graded=defaultdict(dict)
    def parse_saves(s):return [] if s=='-' else s.rstrip(',').split(',')
    for line in proc.stdout.splitlines():
        key,ply,played,in_pair,forced,a,b,sa,sb=line.split()
        i=int(ply)
        if i in graded[key]:raise ValueError(key)
        graded[key][i]=dict(played=played,playedInPair=bool(int(in_pair)),forced=parse_saves(forced),mixed=None if a=='-' else [a,b],
                             saves=[parse_saves(sa),parse_saves(sb)])
    for key,positions in graded.items():
        panel,_,seat=key.split('/')
        game=data[key]; nonwin=game['result']!=('1-0' if seat=='white' else '0-1')
        board=referee.FowBoard()
        counts=Counter()
        missed=set()
        for f,next_f in zip(game['frames'],game['frames'][1:]):
            counts[referee.position_key(board)]+=1
            i=f['ply']
            if i in positions:
                r=positions[i]
                if next_f['move']!=r['played'] or board.turn!=(seat=='white'):raise ValueError((key,i))
                for forced in r['forced']:
                    if verify(board,counts,forced)['safe']:raise ValueError('False forced win')
                if r['forced']:
                    totals[panel]['forcedPositions']+=1
                    if r['played'] not in r['forced']:missed.add('forced')
                if r['mixed']:
                    a,b=[verify(board,counts,m) for m in r['mixed']]
                    if a['view']!=b['view'] or a['menu']!=b['menu'] or not a['safe'] or not b['safe'] or set(a['safe'])&set(b['safe']):
                        raise ValueError('False hidden mixed attack')
                    if [a['safe'],b['safe']] != r['saves']:raise ValueError('Referee disagrees on defense')
                    r['bothAttack']=a['attacked'] and b['attacked']
                    r['defenderView']=a['view'];r['replyMenu']=a['menu']
                    totals[panel]['mixedPositions']+=1
                    totals[panel]['mixedBothAttack']+=r['bothAttack']
                    if not r['forced'] and not r['playedInPair']:missed.add('mixed')
            board.push_uci(next_f['move'])
        for kind in missed:
            totals[panel][kind+'MissedGames']+=1
            totals[panel][kind+'MissedNonwins']+=nonwin
    gates={kind:all(totals[p][kind+'MissedNonwins']>=n for p,n in (('A3-v10',20),('rc12-v10',15),('rc12-v9',5),('rc12-v8',5))) for kind in ('mixed','forced')}
    result=dict(gates=gates,summary=totals,positions=graded,sources=wanted,digests={p.name:sha(p) for p in (probe,HERE/'probe.cpp',HERE/'protocol.json',Path(__file__))})
    with (output/'decision.json.gz').open('xb') as dest:dest.write(gzip.compress(json.dumps(result,separators=(',',':')).encode(),mtime=0))
    print(json.dumps(dict(gates=gates,summary=totals),indent=2))


if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]),list(map(Path,sys.argv[3:])))
