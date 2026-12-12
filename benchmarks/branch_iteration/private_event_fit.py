"""Train event-conditioned players and an action-blind control on identical minibatches."""
from collections import Counter
import json
from pathlib import Path
import random
import sys
import time

import numpy as np
import torch
from torch.nn import functional as F

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.branch_iteration.private_dynamics_fit import batch, digest, load_data
from benchmarks.compute_slot import compute_slot
from research.private_event_search import EventPlayer, project_move, response_event


def save(path, value):
    with path.open("x") as f:
        json.dump(value,f,indent=2)
        f.write("\n")


@torch.inference_mode()
def evaluate(model, held):
    sums=Counter()
    support=Counter()
    for x in zip(*(v.split(64) for v in held),strict=True):
        obs,prev,n,a,targets,term,points=x
        state,fields,current=model.encode(obs,prev,n)
        y=response_event(targets,term)
        after=model.after_move(state,a)
        mass=model.events(after).softmax(1)
        values=model.returns(after).sigmoid()
        base=current if model.blind else project_move(current,a)
        logs=torch.stack([model.decode(after,fields,base,torch.full_like(y,i)).log_softmax(-1)
                          for i in range(4)],1)
        marg=torch.logsumexp(mass.log()[:,:,None,None,None]+logs,1)
        token=marg.gather(-1,targets[...,None]).squeeze(-1)
        changed=targets!=current[:,None]
        current_copy=torch.where(changed,0.1/13,0.9)
        sums.update(turns=len(y),symbols=targets.numel(),changed=int(changed.sum()),
                    tokenLoss=-float(token.sum()),changeLoss=-float(token[changed].sum()),
                    copyLoss=-float(current_copy.log().sum()),
                    eventLoss=float(F.nll_loss(mass.log(),y,reduction="sum")),
                    returnSquaredError=float((((mass*values).sum(-1)-points)**2).sum()),
                    halfSquaredError=float(((points-.5)**2).sum()),
                    correct=int((marg.argmax(-1)==targets).sum()),
                    correctChanged=int((marg.argmax(-1)[changed]==targets[changed]).sum()),
                    entropy=float((-(mass.log()*mass).sum(-1)).sum()))
        support.update(y.tolist())
    return dict(turns=sums["turns"],eventSupport=dict(support),
                tokenNLL=sums["tokenLoss"]/sums["symbols"],copyNLL=sums["copyLoss"]/sums["symbols"],
                changedNLL=sums["changeLoss"]/sums["changed"],changedAccuracy=sums["correctChanged"]/sums["changed"],
                accuracy=sums["correct"]/sums["symbols"],eventNLL=sums["eventLoss"]/sums["turns"],
                valueMSE=sums["returnSquaredError"]/sums["turns"],halfMSE=sums["halfSquaredError"]/sums["turns"],
                effectiveEvents=float(np.exp(sums["entropy"]/sums["turns"])))


def fixtures():
    board=torch.ones(4,64,dtype=torch.long)
    initial=[(4,7),(36,2),(52,2),(8,2)]
    for i,(square,token) in enumerate(initial): board[i,square]=token
    board[0,7]=5
    board[1,35]=8
    out=project_move(board,torch.tensor([[4,6,0],[36,43,0],[52,60,4],[8,16,0]]))
    assert (out[0,4:8].tolist()==[1,5,7,1] and out[1,35]==1 and out[1,43]==2
            and out[2,60]==3 and out[3,16]==2)
    views=out[:,None].repeat(1,2,1)
    views[1,1,43]=8
    views[2,1,2]=9
    labels=response_event(views,torch.tensor([1,0,0,0]))
    assert labels.tolist()==[0,1,2,3]


def run(path):
    p=json.loads(path.read_text())
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    torch.set_num_threads(2)
    fixtures()
    groups=[load_data(ROOT/p["publicCorpus"],"train"),load_data(ROOT/p["interventions"])]
    valid=load_data(ROOT/p["publicCorpus"],"validation")
    held=batch([valid],2048,p["window"],random.Random(154019999))
    results={}
    for name,seed,blind in (("primary",p["seeds"][0],False),("replica",p["seeds"][1],False),
                           ("action-blind",p["seeds"][0],True)):
        rng=random.Random(seed)
        torch.manual_seed(seed)
        model=EventPlayer(p["hidden"],blind)
        opt=torch.optim.AdamW(model.parameters(),lr=.002)
        started=time.monotonic()
        for step in range(p["steps"]):
            x=batch(groups,p["batch"],p["window"],rng)
            loss=model.loss(x)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),5,error_if_nonfinite=True)
            opt.step()
        ckpt=out/(name+".pt")
        torch.save(model.state_dict(),ckpt)
        result=evaluate(model,held)
        reloaded=EventPlayer(p["hidden"],blind)
        reloaded.load_state_dict(torch.load(ckpt,weights_only=True))
        with torch.inference_mode():
            small=tuple(v[:16] for v in held)
            assert torch.equal(model.loss(small),reloaded.loss(small))
            if blind:
                state,_,_=model.encode(*small[:3])
                assert torch.equal(model.after_move(state,small[3]),model.after_move(state,small[3].roll(1,0)))
        result.update(hash=digest(ckpt),seed=seed,seconds=time.monotonic()-started)
        save(out/(name+"-forecast.json"),result)
        results[name]=result
        print(name,json.dumps(result),flush=True)
    passes=all(results[k]["tokenNLL"]<results[k]["copyNLL"] and
               results[k]["eventNLL"]<results["action-blind"]["eventNLL"] for k in ("primary","replica"))
    files=[path,Path(__file__),ROOT/"research/private_event_search.py",
           ROOT/"benchmarks/branch_iteration/private_dynamics_fit.py",
           *(ROOT/p[k]/"manifest.json" for k in ("publicCorpus","interventions"))]
    save(out/"fit.json",dict(arms=results,forecastGate=passes,hashes={str(f.relative_to(ROOT)):digest(f) for f in files},
                             torch=torch.__version__,device="cpu",validationOnly=True))


if __name__=="__main__":
    with compute_slot("fit private event search checkpoints"):
        run(Path(sys.argv[1]).resolve())
