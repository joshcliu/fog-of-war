"""Clock-free, private-input forecast experiment. No engine or match entry point."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import argparse
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from benchmarks.v6_simulated_belief.study import arrays, save, scores, sha, summarize
from benchmarks.v6_simulated_belief.data import CURRENT, canonical, extract
import numpy as np


def extract_window(task):
    game,parent=task
    # Use the existing extractor for canonical private inputs and reference labels.
    # External evaluation doesn't need the old autoregressive sampler for this ablation.
    rows=extract(({**game,"split":"train"},parent))
    test=game["split"] in ("openings","opponents")
    frames=json.loads(gzip.decompress(Path(game["path"]).read_bytes()))["frames"]
    output=[]
    for row in rows:
        ply=row["ply"]
        side=row["side"]
        if test and ply-int(side=="black") not in parent["testPlies"]:
            continue
        views=np.stack([CURRENT[canonical(frame[side],side=="white")] for frame in frames[ply-7:ply+1]])
        if views.shape!=(8,64) or not np.array_equal(views[-1],row["x"][0]):
            raise ValueError("private window disagrees with original forecast endpoint")
        row["x"]=np.concatenate((row["x"],views),axis=0)
        row.update(game=game["path"],family=game["family"],split=game["split"],opponent=game["opponent"])
        output.append(row)
    return output


def fit(arm,train,validation,plan,out):
    import torch
    from torch.nn import functional as F
    from benchmarks.v6_temporal_belief.model import TemporalBelief
    x,y=train
    vx,vy=validation
    lock=[]
    for seed in plan["seeds"]:
        torch.manual_seed(seed)
        model=TemporalBelief(arm=="ordered").cuda()
        opt=torch.optim.AdamW(model.parameters(),lr=.0007,weight_decay=.008)
        best=float("inf")
        epochs=[]
        dest=out/f"{arm}-{seed}.pt"
        for epoch in range(1,plan["epochs"]+1):
            model.train()
            for ids in torch.randperm(len(x),device="cuda").split(plan["batch"]):
                bx,by=x[ids],y[ids].long()
                hidden=bx[:,0]==13
                truth=model(bx).gather(2,by[:,:,None]).squeeze(2).clamp_min(1e-9)
                king=hidden&(by==6)
                loss=-truth.log()[hidden].mean()-.10*(truth.log()*king).sum()/king.sum().clamp_min(1)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(),2.)
                opt.step()
            model.eval()
            errors=[]
            with torch.inference_mode():
                for bx,by in zip(vx.split(192),vy.split(192)):
                    mask=bx[:,0]==13
                    err=(model(bx)-F.one_hot(by.long(),7)).square().sum(-1)
                    errors.append((err*mask).sum(1)/mask.sum(1))
            error=torch.cat(errors).mean().item()
            if not np.isfinite(error):
                raise ValueError("nonfinite validation metric")
            epochs.append(error)
            if error<best:
                best=error
                best_epoch=epoch
                torch.save(model.state_dict(),dest)
        lock.append(dict(seed=seed,epoch=best_epoch,weights=dest.name,sha256=sha(dest),validationBrier=epochs))
        print(arm,seed,"selected epoch",best_epoch,"validation",best,flush=True)
    return lock


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    plan=json.loads(parser.parse_args().plan.read_text())
    out=Path(plan["output"])
    out.mkdir(parents=True,exist_ok=False)
    for path,expected in plan["hashes"].items():
        if sha(path)!=expected:
            raise RuntimeError("hash mismatch: "+path)
    parent=json.loads(Path(plan["parentPlan"]).read_text())
    original=json.loads(Path(parent["manifest"]).read_text())["games"]
    retain=[g for g in original if g["split"] in ("train","validation")]
    new=json.loads(Path(plan["manifest"]).read_text())
    assert not {g["family"] for g in original}&{g["family"] for g in new}
    assert not {s for g in original for s in g["botSeeds"]}&{s for g in new for s in g["seeds"]}
    grouped=defaultdict(list)
    with ProcessPoolExecutor(max_workers=plan["workers"]) as pool:
        for block in pool.map(extract_window,((g,parent) for g in retain+new),chunksize=3):
            for row in block:
                grouped[row["split"]].append(row)
    print("positions",{k:len(v) for k,v in grouped.items()},flush=True)
    import torch
    from benchmarks.v6_simulated_belief.model import Belief
    from benchmarks.v6_temporal_belief.model import TemporalBelief
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA required")
    torch.cuda.set_per_process_memory_fraction(.15)
    torch.set_num_threads(1)
    train=arrays(grouped["train"])
    validation=arrays(grouped["validation"])
    # Changing only the information supplied to an equal-weight network must
    # give identical predictions if every historical view equals the current one.
    control=TemporalBelief(False).cuda().eval()
    temporal=TemporalBelief(True).cuda().eval()
    temporal.load_state_dict(control.state_dict())
    probe=train[0][:8].clone()
    probe[:,18:26]=probe[:,0:1].clone().expand(-1,8,-1)
    with torch.inference_mode():
        torch.testing.assert_close(control(probe),temporal(probe),rtol=0,atol=0)
    locked={arm:fit(arm,train,validation,plan,out) for arm in ("repeated","ordered")}
    save(out/"locked.json",locked)
    old=Path(plan["frozen"])
    models={}
    for arm,group in [("frozen",json.loads(old.read_text())),*locked.items()]:
        models[arm]=[]
        for row in group:
            path=(old.parent if arm=="frozen" else out)/row["weights"]
            assert sha(path)==row["sha256"]
            net=Belief() if arm=="frozen" else TemporalBelief(arm=="ordered")
            net.load_state_dict(torch.load(path,map_location="cpu",weights_only=True))
            models[arm].append(net.cuda().eval())
    scored=[]
    test=grouped["openings"]+grouped["opponents"]
    with torch.inference_mode():
        for start in range(0,len(test),128):
            chunk=test[start:start+128]
            x,y=arrays(chunk)
            targets=y.cpu().numpy()
            hidden=x[:,0].cpu().numpy()==13
            measurements={}
            for arm,ensemble in models.items():
                probabilities=sum(m(x[:,:18] if arm=="frozen" else x) for m in ensemble)/len(ensemble)
                measurements[arm]=scores(probabilities.cpu().numpy(),targets,hidden)
            for i,row in enumerate(chunk):
                scored.append({**{k:row[k] for k in ("game","family","side","ply","split","opponent")},
                               **{arm:values[i] for arm,values in measurements.items()}})
    save(out/"paired.json",scored)
    results={}
    for split in ("openings","opponents"):
        panel=[r for r in scored if r["split"]==split]
        results[split]={}
        for baseline in ("frozen","repeated"):
            results[split][baseline]=summarize([{**r,"old":r[baseline],"new":r["ordered"]} for r in panel])
    passed=all(s["brier"]["ci95"][0]>0 for panel in results.values() for s in panel.values())
    passed &= all(panel["frozen"][metric]["gain"]>=0 for panel in results.values() for metric in ("kingTop1","occupiedAccuracy"))
    save(out/"report.json",dict(panels=results,passed=passed,device=torch.cuda.get_device_name(),locked=locked,
          gameCounts=dict(Counter(g["split"] for g in retain+new)),positions={k:len(v) for k,v in grouped.items()}))
    print("done; offline gate",passed,flush=True)


if __name__=="__main__":
    main()

