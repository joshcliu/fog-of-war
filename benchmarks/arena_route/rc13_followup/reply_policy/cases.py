"""Select matched archived families before revealing any replies to the forecast worker."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'repeats'))
# The existing archive reader also handles RC7 and public games; this study uses A3 only.
from witness import games

HERE=Path(__file__).resolve().parent
ROUTE=HERE.parents[1]
PLAN=json.loads((HERE/'protocol.json').read_text())


def freeze(archives, public):
    by={}
    for group,ident,game,color in games(archives,public):
        if group.startswith('A3-'):
            opponent=group[3:]
            pair=int(ident.split('-')[1])
            by[opponent,pair,color]=game
    inputs=[]; answers={}
    for opponent in ('v10','v9','v8'):
        pairs=sorted({p for other,p,_ in by if other==opponent},key=lambda p:
            hashlib.sha256(f"{PLAN['id']}/{opponent}/{p}".encode()).digest())
        study=ROUTE.parents[1]/'results/arena-route/sketch5'/('attack-confirm-'+opponent)/'plan.json'
        seed0=json.loads(study.read_text())['firstSeed']
        for index,pair in enumerate(pairs[:12]):
            n=(12,22,32,42)[index%4]
            for color in ('white','black'):
                frames=by[opponent,pair,color]['frames']
                side=int(color=='black')
                p=2*(n-1)+side
                ident=f'{opponent}-{pair:03}-{color}'
                turns=[]
                if p+2<len(frames):
                    for k in range(side,p+1,2):
                        turns.append(dict(views=[frames[k][color]] if k==0 else [frames[k-1][color],frames[k][color]],
                                          bank=frames[k]['clocks'][side],move=frames[k+1]['move']))
                    answers[ident]=frames[p+2]['move']
                else: answers[ident]=None
                inputs.append(dict(id=ident,opponent=opponent,pair=pair,color=color,turn=n,seed=seed0+pair,turns=turns))
    if len(inputs)!=72 or len(answers)!=72:raise ValueError('Invalid landmark panel')
    return inputs,answers


if __name__=='__main__':
    dest=Path(sys.argv[1])
    inputs,answers=freeze(list(map(Path,sys.argv[2:-1])),Path(sys.argv[-1]))
    for name,value in [('cases',inputs),('answers',answers)]:
        with (dest/(name+'.json.gz')).open('xb') as f:
            f.write(gzip.compress(json.dumps(value,separators=(',',':')).encode(),mtime=0))
