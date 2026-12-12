"""Count the implied unavoidable loss rate of a condition on a private observation."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.correction_returns.concealed_threats import attacked,losing_replies

PLAN=ROOT/'benchmarks/plans/visibility-slip-private-gate-rc1.json'


def scan(job):
    group, family, path, expected, opp = job
    if expected:
        assert sha(path)==expected
    frames=read(path)['frames']
    sums=defaultdict(lambda:[0,0,0.])
    examples=[]
    b=FowBoard()
    for i,(frame,nxt) in enumerate(zip(frames,frames[1:])):
        side='white' if b.turn else 'black'
        if i and side!=opp and frame[side]==frames[i-1][side]:
            assert frame[side]==observation(b,b.turn)
            n,losses=losing_replies(b)
            if 0<len(losses)<n:
                danger=attacked(b,b.turn)
                key='threatened' if danger else 'quiet'
                row=sums[key]
                row[0]+=1
                row[1]+=(nxt['move'] in losses)
                row[2]+=.25*len(losses)/n
                if key=='quiet' and nxt['move'] in losses and not examples:
                    examples.append(dict(game=path.stem if expected else path.parent.parent.name,
                                         ply=i,move=nxt['move'],riskOptions=len(losses),legal=n))
        b.push_uci(nxt['move'])
    return group,family,dict(sums),examples


def main():
    historic=ROOT/'results/local-concealed-threats-2026-11-14-v1/games.json'
    public=ROOT/'data/public-top20-2026-11-13-v3/replays'
    jobs=[('public',g['matchup'],public/(g['id']+'.json'),g['sha256'],None)
          for g in read(historic) if g['split']=='held-out']
    base=ROOT/'results/sketch5-promotion-edge-origins-2026-11-14-rc1'
    games=[g for g in read(base/'protocol.json')['games'] if g['stage']=='population']
    jobs.extend((g['opponent'],str(g['seed']),base/g['id']/'game/replay.json',None,g['color']) for g in games)
    groups=defaultdict(lambda:defaultdict(lambda:defaultdict(lambda:np.zeros(3))))
    examples=[]
    with ProcessPoolExecutor(8) as pool:
        for group,family,sums,ex in pool.map(scan,jobs):
            for key,row in sums.items():groups[group][key][family]+=row
            examples.extend(ex)
    data={}
    for group,states in groups.items():
        data[group]={}
        for key,families in states.items():
            matrix=np.array(list(families.values()))
            count,loss,floor=matrix.sum(axis=0)
            draws=matrix[np.random.default_rng(115300003).integers(len(matrix),size=(5000,len(matrix)))].sum(axis=1)
            data[group][key]=dict(decisions=int(count),losses=int(loss),expectedUniformMinimumPoints=floor,
                                  actual=loss/count, minimum=floor/count, families=len(families),
                                  difference95=np.quantile((draws[:,1]-draws[:,2])/draws[:,0],[.025,.975]).tolist())
    passed=all(data.get(g,{}).get('quiet',{}).get('decisions',0)>=10 and
               data[g]['quiet']['difference95'][1]>=0 for g in ('public','auxiliary','misty-resolve'))
    save(ROOT/'results/visibility-slip-private-gate-rc1.json',dict(passed=passed,results=data,examples=examples,
         protocolSha256=sha(PLAN),heldOutGames=126,localGames=len(games)))
    print(json.dumps(data),passed)


if __name__=='__main__':
    with compute_slot("private-observation slip rule on unthreatened held-out positions"):
        main()
