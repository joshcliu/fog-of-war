"""Exercise the complete private decision, all-action fork, fit and wire-checkpoint path."""
from pathlib import Path
import tempfile
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.branch_iteration import study
from benchmarks.submission_composition.study import read,save
from research.branch_iteration import private_logits,play_to,target
from research.selfplay.bot import load


def main():
    plan=read(ROOT/"benchmarks/plans/sketch5-private-policy-iteration-2026-11-15-v1.json")
    with tempfile.TemporaryDirectory(dir=ROOT/".build") as tmp:
        p=dict(plan,output=tmp,epochs=1,batch=1)
        study.init(p)
        # Three private prefixes, both seats, both model lineages. No production seeds.
        rs=[]
        for i,ply in enumerate((4,7,12)):
            s=dict(index=i,seed=132000010+i,white=ply%2==0,ply=ply,
                   opponent=("historical","start","historical")[i],branches=[132000100+2*i,132000101+2*i])
            status,_=study.collect(s)
            if status=="complete":rs.append(read(Path(tmp)/"forks"/f"{i:04d}.json"))
        assert len(rs)>=2
        moves=sum(len(r["legal"])*len(r["returns"]) for r in rs)
        assert all(np.allclose(target(r["prior"],[[0]*len(r["legal"])]),r["prior"]) for r in rs)
        # Averaging teachers from indistinguishable boards must equal teaching their average return.
        fixed=[.8,.2]
        a,b=[1.,-1.],[-1.,1.]
        assert np.allclose((target(fixed,[a])+target(fixed,[b]))/2,target(fixed,[a,b]))
        assert np.all(target(fixed,[b])>0) and np.isclose(sum(target(fixed,[b])),1)
        record=study.fit(p,rs,1)
        model=load(ROOT/record["checkpoint"])
        with torch.inference_mode():
            for r in rs:
                own={int(k):v for k,v in r["own"].items()}
                menu,logits=private_logits(model,r["views"],r["spec"]["white"],own)
                assert list(menu)==r["legal"] and torch.isfinite(logits).all()
        full,*_=play_to({True:model,False:study.MODELS["heldout"]},132000988,None,p["maxPlies"])
        board,counts=study.referee_prefix(full.moves)
        assert tuple(study.outcome(board,counts))==tuple(full.terminal)
        info=dict(completePrefixes=len(rs),allActionTerminalBranches=moves,checkpointReloaded=True,
                  fullGamePlies=len(full.moves),fullGameEnding=full.terminal,
                  platform=sys.platform,scope="local interface and replay checks only")
        save(ROOT/"results/local-private-policy-iteration-contracts-2026-11-15-v2/result.json",info)
        print(info)


if __name__=="__main__":
    with compute_slot("private policy iteration end-to-end contracts"):main()
