import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

def make(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!='a3e2156fde15f9f813754807ab93fe6b53e10be28ac0294a687f57b4768d86db':
        raise ValueError('Changed replay archive')
    plan=Path(__file__).resolve().parents[4]/'results/arena-route/sketch5/attack-confirm-v10/plan.json'
    first_seed=json.loads(plan.read_text())['firstSeed']
    cases=[]
    with tarfile.open(path) as arc:
        for pair in range(30,36):
            target=(12,22,32)[(pair-30)%3]
            for color in ('white','black'):
                side=int(color=='black');name=f'A3-{pair:03d}-{color}'
                frames=json.loads(gzip.decompress(arc.extractfile(name+'.json.gz').read()))['frames']
                turns=[]
                for ply in range(side,len(frames)-1,2):
                    views=[frames[0][color]] if ply==0 else [f[color] for f in frames[ply-1:ply+1]]
                    last=len(turns)+1==target
                    turns.append(dict(views=views,bank=frames[ply]['clocks'][side],forced='-' if last else frames[ply+1]['move']))
                    if last:break
                cases.append(dict(id=name,color=color,seed=first_seed+pair,target=target,
                                  order='ABBA' if (pair+side)%2==0 else 'BAAB',turns=turns if len(turns)==target else []))
    return cases

if __name__=='__main__':
    print(json.dumps(make(Path(sys.argv[1])),separators=(',',':')))
