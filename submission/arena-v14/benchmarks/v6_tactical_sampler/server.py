"""The bot worker receives only private events and compatible placement strings."""
import os
import sys
import time
from pathlib import Path
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.v6_simulated_belief.data import Sightings
from benchmarks.v6_tactical_sampler.cpu_model import Forecast


def main():
    white=sys.argv[1]=='w';model=Path(sys.argv[2])
    pair=[Forecast(model/f'{i}.npz') for i in range(2)]
    mem=Sightings();ply=-1;ack=0
    print('ready',flush=True)
    for line in sys.stdin:
        offset,deadline,count,*rest=line.split();count=int(count)
        if int(offset)!=ack or len(rest)<=count:raise ValueError('private event offset')
        for ev in rest[:count]:
            if len(ev)==64:
                ply+=1;mem.observe(ev,ply,white)
            else:mem.own_move(ev,white)
        ack+=count
        if time.monotonic()>=float(deadline):
            print(ack,'expired',flush=True);continue
        x=mem.pack(ply);probs=(pair[0](x)+pair[1](x))*.5
        boards=np.frombuffer(''.join(rest[count:]).encode(),np.uint8).reshape(-1,64)-48
        hidden=np.flatnonzero(x[0]==13)
        scores=np.log(probs[hidden,boards[:,hidden]].clip(1e-9,1)).sum(1)/4
        print(ack,' '.join(format(float(v),'.10g') for v in scores),flush=True)
if __name__=='__main__':main()
