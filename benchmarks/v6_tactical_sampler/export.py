"""Verify the small CPU inference path against the frozen Torch weights before games."""
import json
import os
from pathlib import Path
import sys
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.v6_simulated_belief.model import Belief
from benchmarks.v6_simulated_belief.data import Sightings,START
from benchmarks.v6_simulated_belief.study import sha,save
from benchmarks.v6_tactical_sampler.cpu_model import Forecast


def main():
    locks=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir()
    torch.set_num_threads(1);rng=np.random.default_rng(17111)
    history=Sightings();xs=[]
    for t in range(20):
        view=''.join(v if v.isupper() or rng.random()<.4 else '?' for v in START)
        history.observe(view,t,True);xs.append(history.pack(t))
    audit=[]
    for i,lock in enumerate(json.loads(locks.read_text())):
        p=locks.parent/lock['weights'];assert sha(p)==lock['sha256']
        net=Belief();net.load_state_dict(torch.load(p,map_location='cpu',weights_only=True));net.eval()
        frozen=out/f'{i}.npz'
        np.savez(frozen,**{k:w.numpy() for k,w in net.state_dict().items()})
        model=Forecast(frozen)
        with torch.inference_mode():expected=net(torch.from_numpy(np.stack(xs))).numpy()
        observed=np.stack([model(x) for x in xs]);error=float(np.abs(observed-expected).max())
        if error>2e-5:raise ValueError(f'CPU forecast parity failed {error}')
        audit.append(dict(source=lock['sha256'],cpu=sha(frozen),maximumError=error))
    save(out/'parity.json',audit)
if __name__=='__main__':main()
