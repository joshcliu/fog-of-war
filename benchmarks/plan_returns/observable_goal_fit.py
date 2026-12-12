"""Fit an interpretable policy over goals and a private policy for pursuing each."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import functools
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from referee import FowBoard,observation,fow_moves,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player
from research.observable_goal_player import GoalPlayer,achievement,features,N_GOALS
from research.private_action_returns import History

PLAN=ROOT/"benchmarks/plans/private-goal-policy-2026-11-16-v1.json"


@functools.lru_cache(maxsize=1)
def source_encoder():
    return Player(ROOT/read(PLAN)["encoder"])


def example_game(record):
    path=ROOT/record["path"]
    assert sha(path)==record["sha256"]
    replay=read(path)
    if replay["reason"] not in ("King capturable","Threefold repetition","50-move rule","No legal moves"):
        return None
    assert replay["result"] in ("1-0","0-1","1/2-1/2")
    board=FowBoard()
    reps=Counter({position_key(board):1})
    histories=[History(True),History(False)]
    blocks=[[],[]]
    data=[]
    frames=replay["frames"]
    for i,(frame,after) in enumerate(zip(frames,frames[1:])):
        assert outcome(board,reps) is None
        for h in histories:
            side="white" if h.white else "black"
            assert frame[side]==observation(board,h.white)
            h.observe(frame[side])
        j=i%2
        h=histories[j]
        side="white" if h.white else "black"
        moves=sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
        assert set(moves)==set(fow_moves(board))
        move=chess.Move.from_uci(after["move"])
        label=moves.index(move)
        phase=len(blocks[j])
        state,options,prior,_=features(h,source_encoder(),moves,phase)
        h.tracker.record_move(move)
        board.push(move);reps[position_key(board)]+=1
        assert observation(board,h.white)==after[side]
        # The terminal frame is not delivered to the bot. Captures and its
        # own pawn/king movements can still be inferred from the chosen move.
        delivered=after[side] if i+1<len(frames)-1 else frame[side]
        event=achievement(frame[side],delivered,move,h.white)
        blocks[j].append((state,options.astype(np.float16),prior,label,event,phase))
        if phase==3 or i+2>=len(frames)-1:
            goal=next((r[4] for r in blocks[j] if r[4]!=4),4)
            target=.5 if replay["result"]=="1/2-1/2" else float((replay["result"]=="1-0")==h.white)
            data.extend((s,x,pr,act,goal,phase,target) for s,x,pr,act,_,phase in blocks[j])
            blocks[j].clear()
    assert not any(blocks) and outcome(board,reps)==(replay["result"],replay["reason"])
    assert len(data)==len(frames)-1
    return data


class Coach(nn.Module):
    def __init__(self, state_size, action_size):
        super().__init__()
        self.state=nn.Linear(state_size,64)
        self.action=nn.Linear(action_size,64)
        self.mix=nn.Linear(64,N_GOALS)
        self.value=nn.Linear(64,N_GOALS)
        self.options=nn.Linear(64,N_GOALS)

    def forward(self,state,actions,prior):
        state=self.state(state).relu()
        options=(self.action(actions)+state[:,None,:]).relu()
        return self.mix(state),self.value(state),self.options(options)+prior[:,:,None]


def batch(data,indices):
    rows=[data[i] for i in indices]
    width=max(len(r[1]) for r in rows)
    options=np.zeros((len(rows),width,rows[0][1].shape[1]),np.float32)
    prior=np.full((len(rows),width),-1e9,np.float32)
    for i,(_,x,pr,*_) in enumerate(rows):
        options[i,:len(x)]=x
        prior[i,:len(x)]=pr
    tensors=(np.stack([r[0] for r in rows]),options,prior,
             np.array([r[3] for r in rows]),np.array([r[4] for r in rows]),
             np.array([r[5]==0 for r in rows]),np.array([r[6] for r in rows],dtype=np.float32))
    return tuple(torch.from_numpy(a) for a in tensors)


def fit(data,valid,seed,p,out):
    rng=np.random.default_rng(seed)
    torch.manual_seed(seed)
    net=Coach(len(data[0][0]),data[0][1].shape[1])
    opt=torch.optim.AdamW(net.parameters(),lr=p["lr"])
    epochs=[]
    for epoch in range(p["epochs"]):
        losses=[];net.train();order=rng.permutation(len(data))
        for start in range(0,len(order),p["batch"]):
            s,x,prior,a,g,first,result=batch(data,order[start:start+p["batch"]])
            mix,value,logits=net(s,x,prior)
            rows=torch.arange(len(s))
            loss=F.cross_entropy(logits[rows,:,g],a)
            if first.any():
                loss=loss+F.cross_entropy(mix[first],g[first])+F.binary_cross_entropy_with_logits(value[rows,g][first],result[first])
            opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),3.);opt.step()
            losses.append(loss.item())
        epochs.append(float(np.mean(losses)))
        print(seed,epoch+1,epochs[-1],flush=True)
    net.eval()
    path=out/f"policy-{seed}.npz"
    np.savez_compressed(path,**{k:v.detach().numpy() for k,v in net.state_dict().items()})
    portable=GoalPlayer(path)
    totals=Counter()
    for start in range(0,len(valid),p["batch"]):
        indices=range(start,min(len(valid),start+p["batch"]))
        s,x,prior,a,g,first,result=batch(valid,indices)
        with torch.no_grad():
            mix,value,logits=net(s,x,prior)
            rows=torch.arange(len(s));cond=logits.softmax(1)
            marginal=(cond*mix.softmax(1)[:,None,:]).sum(2)
            totals.update(turns=len(s),segments=int(first.sum()),rightGoal=int((mix[first].argmax(1)==g[first]).sum()),
                    valueError=float(((value[rows,g].sigmoid()[first]-result[first])**2).sum()),
                    conditionalNll=float(-cond[rows,a,g].clamp_min(1e-20).log().sum()),
                    marginalNll=float(-marginal[rows,a].clamp_min(1e-20).log().sum()))
            for n in (0,len(s)-1):
                st,ac,pr,*_=valid[indices[n]]
                one,two,three=portable.heads(st,ac.astype(np.float32),pr)
                assert np.allclose(one,mix[n].numpy(),atol=3e-5) and np.allclose(two,value[n].sigmoid().numpy(),atol=3e-5)
                assert np.allclose(three,logits[n,:len(ac)].numpy(),atol=3e-5)
    return dict(sha256=sha(path),epochs=epochs,heldout=totals)


def main():
    p=read(PLAN);out=ROOT/p["output"];out.mkdir(exist_ok=False)
    families=read(ROOT/p["families"])
    archive=ROOT/"data/public-top20-2026-11-13-v3/manifest.json"
    manifest=read(archive);assert manifest["bothTop20"]
    known={v["id"]:v for v in manifest["games"]}
    assert not {r["group"] for r in families["train"]}&{r["group"] for r in families["validation"]}
    paths=[PLAN,Path(__file__).resolve(),ROOT/"research/observable_goal_player.py",ROOT/"research/private_action_returns.py",
           ROOT/"research/full_menu_player.py",ROOT/p["encoder"],ROOT/p["families"],archive,ROOT/"vendor/mit-starter/referee.py",
           ROOT/"vendor/mit-starter/uniform_random.py"]
    pins={str(f.relative_to(ROOT)):sha(f) for f in paths}
    cohorts={};data={}
    for split,want in (("train",768),("validation",96)):
        records=families[split];assert len(records)==len({r["group"] for r in records})==want
        for r in records:
            assert known[r["id"]]["sha256"]==r["sha256"] and known[r["id"]]["path"]==r["path"]
            pins[r["path"]]=r["sha256"]
        rows=[];included=0
        with ProcessPoolExecutor(4) as pool:
            for game in pool.map(example_game,records,chunksize=2):
                if game is not None:
                    rows.extend(game);included+=1
        counts=Counter(r[4] for r in rows if r[5]==0)
        assert len(counts)==N_GOALS
        cohorts[split]=dict(games=included,excluded=len(records)-included,turns=len(rows),startGoals=counts)
        data[split]=rows;print(split,cohorts[split],flush=True)
    save(out/"inputs.json",pins);save(out/"cohorts.json",cohorts)
    torch.set_num_threads(4)
    fits={str(seed):fit(data["train"],data["validation"],seed,p,out) for seed in p["seeds"]}
    save(out/"fit.json",fits)


if __name__=="__main__":
    with compute_slot("train achievement-conditioned four-turn chess policies"):main()
