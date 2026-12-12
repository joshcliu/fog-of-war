"""Post-fit diagnostics on the frozen validation sample used by the development fit."""
import json
from pathlib import Path
import random
import sys
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.branch_iteration.private_dynamics_fit import batch, digest, load_data
from benchmarks.compute_slot import compute_slot
from research.private_dynamics import PrivateDynamics


def review(path):
    p=json.loads(path.read_text())
    folder=ROOT/p["output"]
    ckpt=folder/"private-dynamics.pt"
    receipt=json.loads((folder/"review.json").read_text())
    assert digest(ckpt)==receipt["checkpointSha256"]
    torch.set_num_threads(2)
    model=PrivateDynamics(p["hidden"],p["chanceOutcomes"])
    model.load_state_dict(torch.load(ckpt,weights_only=True))
    obs, previous, n, moves, future, terminal, points=batch(
        [load_data(ROOT/p["publicCorpus"],"validation")],receipt["validationTurns"],
        p["historyPlies"],random.Random(p["seed"]+1))
    with torch.no_grad():
        state=model.encode(obs,previous,n)
        weights,children,_,value=model.branches(state,moves)
        logprob=model.views(children).reshape(len(n),p["chanceOutcomes"],2,64,14).log_softmax(-1)
        marginal=(weights.exp()[:,:,None,None,None]*logprob.exp()).sum(1)
        current=obs[torch.arange(len(n)),n-1,None,:].expand_as(future)
        changed=current!=future
        prob=marginal.gather(-1,future[...,None]).squeeze(-1)
        copy_prob=torch.where(changed,0.1/13,0.9)
        def scores(probs,predictions):
            return dict(nll=float(-probs.log().mean()),accuracy=float((predictions==future).float().mean()),
                        changedNLL=float(-probs[changed].log().mean()),
                        changedAccuracy=float((predictions[changed]==future[changed]).float().mean()))
        data=dict(positions=len(n),squareTargets=future.numel(),changed=int(changed.sum()),
                  model=scores(prob,marginal.argmax(-1)),copy=scores(copy_prob,current),
                  valueMSE=float((((value*weights.exp()).sum(-1)-points)**2).mean()),
                  constantHalfMSE=float(((.5-points)**2).mean()),
                  meanPriorEffectiveOutcomes=float((-(weights.exp()*weights).sum(-1)).exp().mean()),
                  checkpointSha256=digest(ckpt),auditorSha256=digest(Path(__file__)))
    dest=folder/"forecast-audit.json"
    if dest.exists():
        assert json.loads(dest.read_text())==data
    else:
        dest.write_text(json.dumps(data,indent=2)+"\n")
    print(json.dumps(data))


if __name__=="__main__":
    with compute_slot("audit private dynamics against copying held-out views"):
        review(Path(sys.argv[1]).resolve())
