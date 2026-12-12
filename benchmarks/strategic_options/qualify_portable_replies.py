"""Export the frozen reply head and verify its NumPy predictions on authentic private menus."""
from pathlib import Path
from statistics import median
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.first_reply_study import WEIGHTS
from benchmarks.strategic_options.portable_reply_net import ReplyNet
from benchmarks.strategic_options.wide_policy_reuse import Reuse
from benchmarks.submission_composition.study import read,save,sha
from research.joint_history_player import PrivateHistory


class PortableReuse(Reuse):
    def response(self,white,views,rows,cache):
        menu=tuple(sorted(r.move.decode() for r in rows))
        key=(white,views,menu)
        if key not in cache:
            history=PrivateHistory(white)
            for v in views:
                history.observe(v.decode())
            encoded=history.encode([chess.Move.from_uci(m) for m in menu])
            p=self.reply_net.probabilities(*encoded)
            cache[key]=dict(zip(menu,p,strict=True))
        prior=cache[key]
        prob=np.array([prior[r.move.decode()] if r.prior>0 else 0. for r in rows],dtype=np.float64)
        if not np.isfinite(prob).all() or prob.sum()<=0:
            raise ValueError("Invalid reply probabilities")
        return prob/prob.sum()


def qualify():
    torch.set_num_threads(1)
    folder=ROOT/"results/local-portable-private-replies-2026-11-17-v1"
    folder.mkdir(exist_ok=False)
    fixture=ROOT/"results/local-wide-policy-qualification-2026-11-17-v1/fixtures.json"
    lib=ROOT/"results/local-wide-private-policy-reuse-2026-11-17-v1/wide-policy.so"
    protocol=dict(frozenWeights=sha(WEIGHTS),fixture=sha(fixture),library=sha(lib),
         inferenceSource=sha(Path(__file__).resolve().with_name("portable_reply_net.py")),
         gate="Eight exposed fixtures. All private 32/128 actions must match the Torch player. Each stage action value agrees to 0.00001. Compare all reply probabilities for up to 16 menus per position to 0.00001. Timing is descriptive.")
    save(folder/"protocol.json",protocol)
    weights=torch.load(WEIGHTS,map_location="cpu",weights_only=True)
    export=folder/"opponent-replies.npz"
    with export.open("xb") as f:
        np.savez_compressed(f,**{k:v.numpy() for k,v in weights.items() if k!="squares" and not k.startswith("value.")})
    normal=Reuse(lib,WEIGHTS)
    portable=PortableReuse(lib,WEIGHTS)
    portable.reply_net=ReplyNet(export)
    maximum=0.
    menus=0
    times=[]
    for i,c in enumerate(read(fixture)):
        row=c["row"];roots=[row["roots"][j] for j in c["order"]]
        white=row["ply"]%2==1
        sampled=set()
        for fen in roots:
            for action in c["actions"]:
                edges=normal.expand(fen,c["views"][-1],action)
                if not isinstance(edges,tuple):continue
                _,views,replies=edges
                key=(views,tuple(sorted(e.move for e in replies)))
                if key in sampled:continue
                a=normal.response(white,views,replies,{})
                b=portable.response(white,views,replies,{})
                maximum=max(maximum,float(np.max(abs(a-b))))
                menus+=1;sampled.add(key)
                if len(sampled)==16:break
            if len(sampled)==16:break
        record={}
        for arm,engine in ((("ref",normal),("portable",portable)) if i%2==0 else (("portable",portable),("ref",normal))):
            record[arm]=engine.choose(row,c["views"],c["actions"],roots,monotonic()+60.)
            assert [s["n"] for s in record[arm]["stages"]]==[32,128]
        times.append(record)
    error=max(abs(x-y) for r in times for a,b in zip(r["ref"]["stages"],r["portable"]["stages"],strict=True)
              for x,y in zip(a["values"],b["values"],strict=True))
    equal=all(a["choice"]==b["choice"] for r in times for a,b in zip(r["ref"]["stages"],r["portable"]["stages"],strict=True))
    result=dict(origins=len(times),menus=menus,maxProbabilityError=maximum,maxActionValueError=error,identicalDecisions=equal,
         numpyOnlyHeadBytes=export.stat().st_size,exportHash=sha(export),torchMedian=median(r["ref"]["seconds"] for r in times),
         portableMedian=median(r["portable"]["seconds"] for r in times),passed=equal and max(maximum,error)<1e-5)
    save(folder/"review.json",dict(summary=result,rows=times))
    print(result)


if __name__=="__main__":
    with compute_slot("validate submission-portable private opponent predictions"):
        qualify()
