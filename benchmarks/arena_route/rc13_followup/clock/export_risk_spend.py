"""Read private telemetry and referee clocks from immutable archived games, one game at a time."""
from pathlib import Path
import gzip
import json
import sys

ROOT=Path('/mnt/md0/jcliu/fow-arena-route/runs')


def audit(directory, slot):
    arm,pair,color=slot.split('-')
    file=directory/'games'/(slot+'.json.gz')
    g=json.loads(gzip.decompress(file.read_bytes()));frames=g['frames']
    rows=[json.loads(line) for line in (directory/'metrics'/(slot+'.candidate.jsonl')).read_bytes().splitlines()]
    side=int(color=='black');plies=list(range(side,len(frames)-1,2))
    base=dict(study=directory.name,slot=slot,pair=int(pair),color=color,result=g['result'])
    if len(plies)!=len(rows):return dict(**base,exclude='action count')
    found=[];searched=0;eligible=0
    for turn,(ply,row) in enumerate(zip(plies,rows),1):
        if row['decision']!=turn or row['move']!=frames[ply+1]['move'] or abs(row['bank']-frames[ply]['clocks'][side])>.0001:
            return dict(**base,exclude='action or clock mismatch on turn '+str(turn))
        if row.get('decisionSource')!='search':continue
        searched+=1
        if turn<12 or row['bank']<60 or not row.get('positions') or row.get('kingScanned')!=row['positions']:continue
        risk=row.get('kingRiskBestWhole' if row.get('kingOverride') else 'kingRiskWhole')
        least=row.get('kingRiskLeast')
        if risk is None or least is None:continue
        if not 0<=least<=risk+.000001 or not 0<=risk<=1.000001:raise ValueError(('invalid',slot,turn,risk,least))
        eligible+=1
        if risk-least<.05:continue
        loss='0-1' if color=='white' else '1-0'
        lost=(ply+1==len(frames)-1 and g['reason']=='King capturable' and g['result']==loss)
        spent=row['bank']-frames[ply+1]['clocks'][side]+2
        found.append([turn,row['move'],row['bank'],spent,risk,least,int(lost)])
    return dict(**base,searched=searched,eligible=eligible,triggered=found)


if __name__=='__main__':
    with gzip.GzipFile(fileobj=sys.stdout.buffer,mode='wb',mtime=0) as output:
        for cohort,arm in [('attack-confirm','A3'),('v11rc7-confirm','v11')]:
            for op in ('v10','v9','v8'):
                d=ROOT/(cohort+'-'+op)
                paths=sorted((d/'games').glob(arm+'-*.json.gz'))
                if not paths:raise ValueError(d)
                for p in paths:
                    row=audit(d,p.name.split('.')[0])
                    output.write((json.dumps(row,separators=(',',':'))+'\n').encode())
