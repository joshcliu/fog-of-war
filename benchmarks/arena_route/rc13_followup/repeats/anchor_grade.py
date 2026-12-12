"""Run and grade the privileged eight-ply feasibility check on frozen warning IDs."""
from collections import Counter,defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from hidden_recapture.study import referee, sources


def run(program, signals, public, paths):
    prior=json.loads(gzip.decompress(signals.read_bytes()))
    records=prior['receipts']
    inputs=[]
    warnings=set()
    for panel,slot,color,game in sources(paths, public):
        key=panel+'/'+slot
        t=records[key]['shuttle']
        if t is None:
            continue
        if key in warnings:raise ValueError('Duplicate input')
        warnings.add(key)
        frames=game['frames']
        anchor=referee.FowBoard()
        for frame in frames[1:t-7]:
            anchor.push(referee.chess.Move.from_uci(frame['move']))
        if len(anchor.move_stack)!=t-8 or referee.observation(anchor,color=='white')!=frames[t-8][color]:
            raise ValueError(('Anchor mismatch',key))
        inputs.extend((key,anchor.fen(en_passant='fen')))
        inputs.extend(frames[p][color] for p in range(t-8,t))
        inputs.extend(frames[p]['move'] for p in range(t-6,t+1,2))
    data=('\n'.join(inputs)+'\n').encode()
    got=subprocess.check_output([program],input=data)
    rows={}
    for line in got.decode().splitlines():
        key,status,work,peak,odds=line.split()
        if key in rows or status not in ('state_limit','work_limit','scored','empty'):
            raise ValueError(line)
        rows[key]=dict(status=status,work=int(work),peak=int(peak),probability=float(odds))
        if not 0<=float(odds)<=1.0000000001:raise ValueError('Invalid probability')
    if set(rows)!=warnings:raise ValueError('Missing or unknown output')
    grouped=defaultdict(Counter)
    for key,case in records.items():
        p=key.split('/')[0]
        r=grouped[p]
        r['games']+=1
        r['positive']+=case['positive']
        if key not in rows:continue
        row=rows[key]
        r[row['status']]+=1
        correct=case['positive'] and case['shuttle']==case['last']
        alert=row['status']=='scored' and row['probability']>=.6
        r['alerts']+=alert
        r['true']+=alert and correct
        row['trueEnding']=correct
    pooled=sum((grouped[p] for p in ('RC7-v8','RC7-v9','RC7-v10')),Counter())
    passed=(pooled['true']>=8 and pooled['true']>=.60*pooled['alerts'] and pooled['true']>=.25*pooled['positive']
            and all(grouped[p]['true'] for p in ('RC7-v8','RC7-v9','RC7-v10')))
    return dict(advance=bool(passed),panels=grouped,pooledRC7=pooled,rows=rows,
                sealedInputHash=hashlib.sha256(data).hexdigest(),sealedOutputHash=hashlib.sha256(got).hexdigest(),
                sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [program,signals,public,*paths]})


if __name__=='__main__':
    output,program,signals,public,*paths=map(Path,sys.argv[1:])
    r=run(program,signals,public,paths)
    with gzip.open(output,'xt') as f:json.dump(r,f,separators=(',',':'))
    print(r['advance'],r['pooledRC7'],r['panels']['A3-v10'])
