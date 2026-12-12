"""Train matched spatial players on expert actions and the consequences of other legal moves."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import PUBLIC, ARCHIVE, frames, weights
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player
from research.private_action_returns import History
from research.private_move_filter import MoveFilter
from research.spatial_belief_player import SpatialPolicy, actions, planes, priors
from research.terminal_plan_player import load

PLAN = ROOT/"benchmarks/plans/spatial-belief-player-2026-11-16-v1.json"
ARMS = ("current","recurrent")


def select(p):
    earlier = read(ROOT/p["source"]/"families.json")
    used = {r["group"] for r in earlier["validation"]}
    games = {r["id"]:r for r in read(ARCHIVE)["games"]}
    candidates = {}
    with gzip.open(PUBLIC/"private-trajectories.jsonl.gz","rt") as f:
        for line in f:
            r = json.loads(line)
            if r["prefix"]!="white" or r["split"]!="validation" or r["group"] in used:
                continue
            key = hashlib.sha256(f'{p["seed"]} {r["group"]} {r["game"]}'.encode()).hexdigest()
            group = r["group"]
            candidates[group] = min((key,r["game"]),candidates.get(group,(key,r["game"])))
    val = [dict(group=g,id=i,path=games[i]["path"],sha256=games[i]["sha256"])
           for (_,i),g in sorted((x,g) for g,x in candidates.items())[:48]]
    assert len(val)==48
    train = earlier["train"][:512]
    assert not {x["group"] for x in train} & {x["group"] for x in val}
    return dict(train=train,validation=val)


@lru_cache(maxsize=1)
def baselines():
    p = read(PLAN)
    old = read(ROOT/"benchmarks/plans/terminal-plan-selfplay-2026-11-16-v1.json")
    assert sha(ROOT/p["base"])==p["checkpointSha256"]
    assert sha(ROOT/old["encoder"])==old["hashes"][old["encoder"]]
    assert sha(ROOT/p["source"]/"model.npz")==p["filterSha256"]
    return Player(ROOT/old["encoder"]),load(ROOT/p["base"]),weights(ROOT/p["source"]/"model.npz")


def sample(spec):
    idx,row = spec
    white = idx%2 == 0
    side = "white" if white else "black"
    encoder,base,learned = baselines()
    trackers = [MoveFilter(white,learned,flag) for flag in (False,True)]
    history = History(white)
    board = FowBoard()
    fs = frames(row)
    items = []
    skipped = 0
    for ply, f in enumerate(fs[:-1][:109]):
        view = f[side]
        assert observation(board,white)==view
        history.observe(view)
        for tracker in trackers:
            tracker.observe(view)
        actual = chess.Move.from_uci(fs[ply+1]["move"])
        if board.turn == white:
            if ply>=12 and (ply//2 - idx//2)%6==0:
                moves = sorted(history.tracker.legal_moves(),key=lambda m:m.uci())
                assert set(moves)==set(fow_moves(board))
                allowed,mix,probs = priors(history,encoder,base,moves)
                candidates = [moves[i] for i in allowed]
                if actual not in candidates:
                    skipped += 1
                else:
                    obs = [planes(t) for t in trackers]
                    offers = actions(history.view,candidates,white)
                    prior = np.log(np.maximum(mix @ probs,1e-12))
                    # Labels are attached after the private model inputs are finalized.
                    risks = []
                    for m in candidates:
                        board.push(m)
                        risks.append((board.is_attacked_by(not white,board.king(white)),
                                      board.is_attacked_by(white,board.king(not white))))
                        board.pop()
                    items.append((np.stack(obs),offers,prior,candidates.index(actual),
                                  np.array(risks,dtype=np.float32),row["group"],ply))
            history.tracker.record_move(actual)
            for tracker in trackers:
                tracker.record_move(actual)
        board.push(actual)
    return items,skipped


def tensors(examples,indices,arm):
    import torch
    rows = [examples[int(i)] for i in indices]
    n = max(len(x[1]) for x in rows)
    offers = np.zeros((len(rows),n,4),dtype=np.int64)
    prior = np.full((len(rows),n),-1e4,dtype=np.float32)
    valid = np.zeros((len(rows),n),dtype=bool)
    labels = np.zeros((len(rows),n,2),dtype=np.float32)
    target = []
    for i,r in enumerate(rows):
        k = len(r[1])
        offers[i,:k] = r[1]; prior[i,:k] = r[2]; labels[i,:k] = r[4]
        valid[i,:k] = True; target.append(r[3])
    return [torch.from_numpy(x) for x in (np.stack([r[0][arm] for r in rows]),offers,prior,valid,labels,np.array(target))]


def fit(train, p, arm, out):
    import torch
    from torch import nn
    from torch.nn import functional as F
    class Network(nn.Module):
        def __init__(self):
            super().__init__()
            self.first = nn.Conv2d(23,24,3,padding=1)
            self.second = nn.Conv2d(24,24,3,padding=1)
            self.role = nn.Embedding(6,8)
            self.promo = nn.Embedding(6,4)
            self.joint = nn.Linear(108,48)
            self.out = nn.Linear(48,3)

        def forward(self,x,m):
            cells = self.second(self.first(x).relu()).relu().flatten(2).transpose(1,2)
            fr,to,role,promo = m.unbind(-1)
            i = torch.arange(len(x))[:,None]
            state = torch.cat((cells.mean(1),cells.amax(1)),dim=-1)[:,None].expand(-1,m.shape[1],-1)
            return self.out(self.joint(torch.cat((cells[i,fr],cells[i,to],state,self.role(role),
                                                   self.promo(promo)),dim=-1)).relu())
    torch.manual_seed(p["seed"])
    torch.set_num_threads(2)
    rng = np.random.default_rng(p["seed"])
    model = Network()
    opt = torch.optim.AdamW(model.parameters(),lr=p["learningRate"])
    losses = []
    for epoch in range(p["epochs"]):
        order = rng.permutation(len(train))
        batch_losses = []
        for first in range(0,len(order),p["batch"]):
            x,m,b,mask,labels,y = tensors(train,order[first:first+p["batch"]],arm)
            logits = model(x,m)
            loss = F.cross_entropy(b+logits[:,:,0],y) + F.binary_cross_entropy_with_logits(logits[:,:,1:][mask],labels[mask])
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),3.,error_if_nonfinite=True)
            opt.step()
            batch_losses.append(float(loss.detach()))
        losses.append(float(np.mean(batch_losses)))
    np.savez_compressed(out,**{k:v.detach().numpy() for k,v in model.state_dict().items()})
    portable = SpatialPolicy(out)
    for i in range(min(16,len(train))):
        x,m,*_ = tensors(train,[i],arm)
        with torch.no_grad():
            reference = model(x,m)[0].numpy()
        assert np.allclose(portable.values(train[i][0][arm],train[i][1]),reference,rtol=2e-5,atol=2e-5)
    return dict(losses=losses,sha256=sha(out),runtimeParityExamples=16,torch=torch.__version__)


def main():
    p = read(PLAN)
    out = ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    rows = select(p)
    save(out/"split.json",rows)
    datasets = {}
    skipped = {}
    for split in ("train","validation"):
        with ProcessPoolExecutor(4) as pool:
            batches = list(pool.map(sample,enumerate(rows[split]),chunksize=4))
        datasets[split] = [item for items,_ in batches for item in items]
        skipped[split] = sum(n for _,n in batches)
    trained = {}
    for i,arm in enumerate(ARMS):
        trained[arm] = fit(datasets["train"],p,i,out/(arm+".npz"))
    files = (Path(__file__),ROOT/"research/spatial_belief_player.py",ROOT/"research/private_move_filter.py",PLAN,
             ROOT/"benchmarks/plan_returns/spatial_games.py",ROOT/"benchmarks/plan_returns/filter_games.py")
    save(out/"seal.json",dict(training=trained,sources={str(f.relative_to(ROOT)):sha(f) for f in files}))
    models = [SpatialPolicy(out/(a+".npz")) for a in ARMS]
    groups = {}
    for x,m,b,y,labels,g,ply in datasets["validation"]:
        estimates = [b] + [b+models[i].values(x[i],m)[:,0] for i in range(2)]
        metrics = []
        for v in estimates:
            metrics.append((np.logaddexp.reduce(v)-v[y],int(y in np.argsort(-v,kind="stable")[:3]),
                            int(v.argmax()==y),labels[v.argmax(),0],labels[v.argmax(),1]))
        groups.setdefault(g,[]).append(metrics)
    sample_array = np.array([np.mean(v,axis=0) for v in groups.values()])
    avg = sample_array.mean(0)
    assert np.isfinite(avg).all()
    gate = avg[2,0]<avg[0,0] and avg[2,1]>avg[0,1] and avg[2,1]>=avg[1,1]
    delta = sample_array[:,2]-sample_array[:,1]
    rng = np.random.default_rng(p["bootstrapSeed"])
    ci = np.quantile(delta[rng.integers(len(delta),size=(10000,len(delta)))].mean(1),[.025,.975],axis=0)
    save(out/"review.json",dict(counts={k:len(v) for k,v in datasets.items()},excludedExpertMoves=skipped,
         validationFamilies=len(groups),metrics=["NLL","top3","top1","truthUnsafeTop","truthThreatensKingTop"],
         scores=dict(zip(("starting",*ARMS),avg.tolist())),paired95RecurrentMinusCurrent=ci.tolist(),gate=bool(gate)))
    print(read(out/"review.json"),flush=True)


if __name__ == "__main__":
    with compute_slot("fit posterior-conditioned spatial move policies"):
        main()
