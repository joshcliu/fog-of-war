"""Distill legal-action comparisons from completed native search into private players."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
import torch
from torch.nn import functional as F
from referee import FowBoard,observation,fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.joint_history_study import collate
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.submission_composition.study import read,save,sha
from research.joint_history_player import JointPlayer,PrivateHistory

PLAN=ROOT/"benchmarks/plans/private-search-value-distillation-2026-11-16-v1.json"


def extract(params):
    directory, spec, split, key = params
    data=[]
    counts=Counter()
    folder=Path(directory)/f"game-{spec['index']:04d}"
    files=read(folder/"result.json")
    assert files["spec"]==spec and files["audit"]["passed"]
    replay=read(folder/"referee.json")
    assert tuple(replay["moves"][:8])==key
    pins={}
    for white,side in ((True,"white"),(False,"black")):
        private_path=folder/(side+"-private.json")
        assert files["files"][private_path.name]==sha(private_path)
        pins[str(private_path.relative_to(ROOT))]=files["files"][private_path.name]
        private=read(private_path)
        if not any(d["teacher"] for d in private["decisions"].values()):
            continue
        logfile=folder/side/"private-rpc.jsonl"
        pins[str(logfile.relative_to(ROOT))]=sha(logfile)
        native={}
        for line in logfile.open():
            entry=json.loads(line)
            reply=entry["value"]
            if entry["direction"]=="output" and reply.get("row"):
                ply=reply["ply"]
                assert ply not in native
                native[ply]=reply
        history=PrivateHistory(white);board=FowBoard()
        for i,uci in enumerate(replay["moves"]):
            view=private["observations"][i]
            assert view==observation(board,white)
            history.observe(view)
            m=chess.Move.from_uci(uci)
            if board.turn==white:
                d=private["decisions"][str(i)]
                assert d["move"]==uci==private["ownMoves"][str(i)]
                if i>=8 and d["targetEligible"] and d["source"]=="search" and d["teacher"]:
                    counts["eligibleSearch"]+=1
                    r=native[i];guard=r["row"].get("kingGuard") or {};values=guard.get("values") or {}
                    moves=sorted(history.tracker.legal_moves(),key=lambda m:m.uci())
                    menu=[m.uci() for m in moves]
                    assert r["observation"]==view and uci==r["move"]==r["row"]["move"]
                    assert r["legal"]==d["legal"]==menu and set(moves)==set(fow_moves(board))
                    if len(moves)>=2 and guard.get("completed") and set(menu)<=values.keys():
                        assert guard["digest"]==r["row"]["digest"] and guard["endpoint"]==r["row"]["endpoint"]
                        scores=np.array([values[a] for a in menu],dtype=np.float32)
                        assert np.isfinite(scores).all()
                        exposure=targets(board,moves).astype(bool) if split!="train" else None
                        data.append((history.encode(moves),menu.index(uci),scores,exposure,spec["index"]))
                        counts["actions"]+=len(menu)
                    else:
                        counts["unusable"]+=1
                history.record_move(m)
            board.push(m)
    pins[str((folder/"referee.json").relative_to(ROOT))]=sha(folder/"referee.json")
    return data,counts,pins


def batches(data,order,batch):
    for start in range(0,len(order),batch):
        rows=[data[i] for i in order[start:start+batch]]
        tokens,context,actions,mask=collate([r[0] for r in rows])
        values=torch.full(mask.shape,-1e9)
        for i,r in enumerate(rows):values[i,:len(r[2])]=torch.from_numpy(r[2])
        labels=torch.tensor([r[1] for r in rows])
        yield rows,tokens,context,actions,mask,values,labels


def fit(p,arm,seed,data,out):
    torch.manual_seed(seed);rng=np.random.default_rng(seed)
    net=JointPlayer();optimizer=torch.optim.AdamW(net.parameters(),lr=p["lr"]);epochs=[]
    for _ in range(p["epochs"]):
        losses=[];net.train()
        for _,x,c,a,mask,values,labels in batches(data,rng.permutation(len(data)),p["batch"]):
            logits=net(x,c,a)[0].masked_fill(~mask,-1e9)
            loss=F.cross_entropy(logits,labels)
            if arm=="allValues":
                target=(values / p["temperature"]).softmax(-1)
                loss=p["hardWeight"]*loss-(1-p["hardWeight"])*(target*logits.log_softmax(-1)).sum(-1).mean()
            optimizer.zero_grad();loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(),3.);optimizer.step()
            losses.append(float(loss.detach()))
        epochs.append(float(np.mean(losses)))
    path=out/f"{arm}-{seed}.pt";torch.save(net.state_dict(),path)
    return dict(sha256=sha(path),epochs=epochs)


@torch.no_grad()
def evaluate(net,data,p):
    net.eval();groups=defaultdict(list)
    for rows,x,c,a,mask,values,labels in batches(data,range(len(data)),p["batch"]):
        scores=net(x,c,a)[0].masked_fill(~mask,-1e9).numpy()
        for row,pred in zip(rows,scores):
            _,label,targets,risk,group=row
            order=np.argsort(-pred[:len(targets)],kind="stable")
            action=order[0]
            groups[group].append((float(targets.max()-targets[action]),float(risk[action]),float(label in order[:3])))
    return {group:np.mean(rows,axis=0).tolist() for group,rows in groups.items()}


def study():
    p=read(PLAN);out=ROOT/p["output"];out.mkdir(exist_ok=False)
    folder=ROOT/p["collection"];base=read(folder/"protocol.json");games=base["games"]
    assert len(games)==read(folder/"collection.json")["counts"]["games"]==512
    torch.set_num_threads(4);opening={}
    for g in games:
        replay=read(folder/f"game-{g['index']:04d}"/"referee.json")
        opening[g["index"]]=tuple(replay["moves"][:8])
    blocked={split:{opening[g["index"]] for g in games if g["split"]==split} for split in ("test","validation")}
    collected={};sizes={};input_hashes={}
    for split in ("train","validation","test"):
        exclude=blocked["test"]|blocked["validation"] if split=="train" else blocked["test"] if split=="validation" else set()
        cases=[(str(folder),g,split,opening[g["index"]]) for g in games if g["split"]==split and opening[g["index"]] not in exclude]
        rows=[];stats=Counter()
        with ProcessPoolExecutor(4) as pool:
            for data,c,pins in pool.map(extract,cases,chunksize=4):
                rows.extend(data);stats.update(c);input_hashes.update(pins)
        collected[split]=rows
        sizes[split]=dict(eligibleGames=len(cases),gamesWithLabels=len({r[4] for r in rows}),positions=len(rows),counts=stats)
        print(split,sizes[split],flush=True)
    assert all(sizes[s]["gamesWithLabels"]>=16 for s in sizes)
    files=[PLAN,Path(__file__).resolve(),ROOT/"research/joint_history_player.py",
           ROOT/"benchmarks/plan_returns/joint_history_study.py",ROOT/"benchmarks/plan_returns/filter_fit.py",
           ROOT/"vendor/mit-starter/referee.py",ROOT/"vendor/mit-starter/uniform_random.py",folder/"collection.json",folder/"protocol.json"]
    input_hashes.update({str(f.relative_to(ROOT)):sha(f) for f in files})
    save(out/"pins.json",input_hashes);save(out/"cohorts.json",sizes)
    fits={}
    for seed in p["seeds"]:
        for arm in p["arms"]:
            name=f"{arm}-{seed}";fits[name]=fit(p,arm,seed,collected["train"],out)
            print("trained",name,fits[name]["epochs"][-1],flush=True)
    save(out/"fits.json",fits)
    metrics={};details={};seed_gains=[]
    for seed in p["seeds"]:
        cells={}
        for arm in p["arms"]:
            name=f"{arm}-{seed}";path=out/(name+".pt");assert sha(path)==fits[name]["sha256"]
            net=JointPlayer();net.load_state_dict(torch.load(path,weights_only=True))
            for split in ("validation","test"):
                by_game=evaluate(net,collected[split],p)
                metrics.setdefault(split,{})[name]=np.mean(list(by_game.values()),axis=0).tolist()
                if split=="test":cells[arm]=by_game
        keys=sorted(cells["committed"])
        diffs={i:(np.asarray(cells["committed"][i])-cells["allValues"][i]).tolist() for i in keys}
        details[str(seed)]=dict(games=cells,pairedCommittedMinusDense=diffs)
        seed_gains.append(np.array([diffs[i] for i in keys]))
    avg=np.mean(seed_gains,axis=0)
    clusters=defaultdict(list)
    for i,row in zip(keys,avg):clusters[opening[i]].append(row)
    sums=np.array([np.sum(v,axis=0) for v in clusters.values()]);sizes_g=np.array([len(v) for v in clusters.values()])
    draws=np.random.default_rng(p["seeds"][0]+1).integers(len(sums),size=(10000,len(sums)))
    boot=sums[draws].sum(axis=1)/sizes_g[draws].sum(axis=1)[:,None]
    ci=np.quantile(boot,[.025,.975],axis=0)
    passed=all(g[:,0].mean()>0 for g in seed_gains) and ci[0,0]>0 and avg[:,1].mean()>=-.01
    save(out/"test-by-game.json",details)
    summary=dict(cohorts=sizes,measures=["nativeActionValueRegret","actualImmediateExposure","teacherTopThree"],
                 metrics=metrics,pairedGameMeanCommittedMinusDense=avg.mean(0).tolist(),paired95=ci.tolist(),
                 openingFamilies=len(clusters),wholeGameGate=bool(passed))
    save(out/"review.json",summary);print(json.dumps(summary),flush=True)


if __name__=="__main__":
    with compute_slot("train private action-value distillation and matched imitation controls"):study()
