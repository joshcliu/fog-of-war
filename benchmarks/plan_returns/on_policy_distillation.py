"""Distill the native solver on states reached by the learning player."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import gzip
import hashlib
import json
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

import chess
import numpy as np
import torch
from torch.nn import functional as F
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.apprentice_fit import Dataset
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation
from research.joint_history_player import PrivateHistory
from research.search_apprentice import Apprentice

PLAN = ROOT/"benchmarks/plans/on-policy-search-distillation-2026-11-16-v1.json"


@dataclass
class Decision:
    inputs: tuple
    native: int
    policy: np.ndarray
    risk: np.ndarray
    value: float


def opening_hash(moves):
    return hashlib.sha256(" ".join(moves[:8]).encode()).hexdigest()


def source_histories(plan):
    archive = ROOT/plan["experience"]/"private-trajectories.jsonl.gz"
    assert sha(archive) == plan["experienceSha256"]
    previous = read(ROOT/plan["anchors"]/"sources.json")
    openings = {g["group"] for split in ("train","public") for g in previous[split]}
    seeds = {g["spec"]["seed"] for g in previous["train"]}
    games = []
    with gzip.open(archive,"rt") as stream:
        for line in stream:
            game = json.loads(line)
            prefix = read(ROOT/plan["origins"]/game["id"]/"prefix.json")
            openings.add(opening_hash([m["move"] for m in prefix]))
            seeds.add(game["seed"])
            history = PrivateHistory(game["side"]=="white")
            turns = {turn["ply"]:turn for turn in game["turns"]}
            examples = []
            for ply, view in enumerate(game["views"]):
                history.observe(view)
                if ply not in turns:
                    continue
                turn = turns[ply]
                legal = sorted(history.tracker.legal_moves(),key=lambda m:m.uci())
                keys = [move.uci() for move in legal]
                assert keys == turn["legal"]
                if turn["nativePolicy"] is not None:
                    policy = np.array([turn["nativePolicy"].get(key,0.) for key in keys],dtype=np.float32)
                    assert np.isclose(policy.sum(),1.,atol=.0001) and min(policy)>=0
                    counts = [turn["riskCounts"].get(key,[0,0]) for key in keys]
                    risk = np.array([lost/n if n else -1. for n,lost in counts],dtype=np.float32)
                    examples.append(Decision(history.encode(legal),keys.index(turn["native"]),policy,risk,game["terminalPoints"]))
                history.record_move(chess.Move.from_uci(turn["move"]))
            assert examples
            games.append(examples)
    assert len(games)==48 and sum(map(len,games))==1898
    return games, openings, seeds


def pack(examples):
    size = max(len(d.policy) for d in examples)
    mask = np.zeros((len(examples),size),dtype=bool)
    actions = np.zeros((len(examples),size,4),dtype=np.int64)
    risk = np.full(mask.shape,-1.,dtype=np.float32)
    policy = np.zeros(mask.shape,dtype=np.float32)
    for i,d in enumerate(examples):
        n = len(d.policy)
        mask[i,:n] = True
        actions[i,:n] = d.inputs[2]
        risk[i,:n] = d.risk
        policy[i,:n] = d.policy
    inputs = tuple(torch.from_numpy(np.stack([d.inputs[k] for d in examples])) for k in (0,1))
    return (inputs+(torch.from_numpy(actions),), torch.from_numpy(mask), torch.from_numpy(risk),
            torch.tensor([d.native for d in examples]), torch.tensor([d.value for d in examples]), torch.from_numpy(policy))


def objective(model, inputs, mask, risk, native, value, distribution, eligible):
    scores, danger, estimate = model(*inputs)
    played = model.played(scores,danger,mask)
    # Zero the padded entries before multiplication by zero target probabilities.
    logpi = played.log_softmax(dim=1).masked_fill(~mask,0.)
    label_loss = -logpi.gather(1,native[:,None]).squeeze(1)
    if distribution is not None:
        label_loss = .5*label_loss - .5*(logpi*distribution).sum(1)
    pi = (label_loss*eligible).sum()/eligible.sum().clamp_min(1)
    valid = mask & (risk>=0)
    bce = F.binary_cross_entropy_with_logits(danger,risk.clamp_min(0.),reduction="none")
    hazard = ((bce*valid).sum(1)/valid.sum(1).clamp_min(1)).mean()
    return pi+.5*hazard+.25*F.binary_cross_entropy_with_logits(estimate,value)


def fit(plan, arm, original, anchor, games, out):
    model = Apprentice()
    model.load_state_dict(original)
    opt = torch.optim.AdamW(model.parameters(),lr=plan["lr"],weight_decay=.01)
    rng = np.random.default_rng(plan["seed"])
    sample_hash = hashlib.sha256()
    batch = plan["batchPerSource"]
    with (out/(arm+"-fit.jsonl")).open("x") as stream:
        for step in range(plan["steps"]):
            ids = anchor.sample(rng,batch)
            inputs,mask,risk,_,labels,eligible,value,_ = anchor.batch(ids)
            loss = objective(model,inputs,mask,risk,labels,value,None,eligible)
            selection = [(i,int(rng.integers(len(games[i])))) for i in rng.integers(len(games),size=batch)]
            sample_hash.update(np.array(selection,dtype="<i8").tobytes()+ids.astype("<i8").tobytes())
            examples = [games[i][j] for i,j in selection]
            x,m,r,y,v,dist = pack(examples)
            loss = .5*(loss+objective(model,x,m,r,y,v,dist if arm=="mixed" else None,torch.ones_like(y)))
            assert torch.isfinite(loss)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
            opt.step()
            stream.write(json.dumps(dict(step=step,loss=float(loss.detach())))+"\n")
    file = out/(arm+".pt")
    torch.save(model.state_dict(),file)
    return dict(sha256=sha(file),sampleHash=sample_hash.hexdigest())


def heldout(plan, openings, seeds):
    folder = ROOT/plan["matches"]
    assert (folder/"review.json").is_file()
    for game in read(folder/"protocol.json")["games"]:
        if game["stage"]!="screen" or game["model"]!="native":
            continue
        src = folder/game["id"]/"game"
        replay = read(src/"replay.json")
        moves = [frame["move"] for frame in replay["frames"][1:]]
        opening = opening_hash(moves)
        if len(moves)<8 or opening in openings or game["seed"] in seeds:
            continue
        result = read(src/"score.json")
        assert result["game"]==game and result["failedSide"] is None and (src/"audit.json").exists()
        white = game["white"]
        side = "white" if white else "black"
        history = PrivateHistory(white)
        events = [e for e in replay["protocol"]["events"] if e["side"]==side]
        observed = [e["text"] for e in events if e["direction"]=="input" and len(e["text"])==64]
        emitted = [e["text"][5:] for e in events if e["direction"]=="output" and e["text"].startswith("move ")]
        records = [json.loads(line) for line in (src/"actor.jsonl").open()]
        # Each seat is sent views through its last decision. A terminal move by
        # its opponent can leave one additional unrequested view in the referee.
        assert len(observed)==2*len(records)-int(white)
        assert observed==[frame[side] for frame in replay["frames"][:len(observed)]]
        assert emitted==[r["move"] for r in records]==moves[int(not white)::2]
        board = FowBoard()
        examples = []
        for ply,(view,uci) in enumerate(zip(observed,moves[:len(observed)],strict=True)):
            history.observe(view)
            assert view==observation(board,white)
            if white==board.turn:
                legal = sorted(history.tracker.legal_moves(),key=lambda m:m.uci())
                assert legal==sorted(fow_moves(board),key=lambda m:m.uci())
                played = chess.Move.from_uci(uci)
                row = records[ply//2]
                assert row["ply"]==ply and row["move"]==uci
                if ply>=8 and row["source"] in ("search","search_checkpoint"):
                    x = history.encode(legal)
                    # The full board is confined to retrospective labels.
                    risk = targets(board,legal).astype(np.float32)
                    examples.append(Decision(x,legal.index(played),np.zeros(len(legal),dtype=np.float32),risk,result["points"]))
                history.record_move(played)
            board.push_uci(uci)
        if examples:
            yield game,opening,examples


@torch.inference_mode()
def metrics(model, examples):
    rows = []
    for start in range(0,len(examples),64):
        x,mask,actual,labels,_,_ = pack(examples[start:start+64])
        policy,risk,_ = model(*x)
        scores = model.played(policy,risk,mask)
        best = scores.argmax(1)
        ix = torch.arange(len(scores))
        rows.extend(zip((-scores.log_softmax(1)[ix,labels]).tolist(),(best==labels).tolist(),actual[ix,best].tolist()))
    rows = np.array(rows)
    return dict(nll=float(rows[:,0].mean()),top1=float(rows[:,1].mean()),exposure=int(rows[:,2].sum()),
                choices=len(rows))


def components(games):
    members = [{i} for i in range(len(games))]
    def related(a,b):
        return any(games[x]["seed"]==games[y]["seed"] or games[x]["opening"]==games[y]["opening"] for x in a for y in b)
    clusters = []
    for group in members:
        merge = [other for other in clusters if related(group,other)]
        clusters = [other for other in clusters if other not in merge]
        clusters.append(set.union(group,*merge))
    return [sorted(group) for group in clusters]


def summarize(rows):
    names = ("original","hard","mixed")
    defenders = sorted({row["opponent"] for row in rows})
    def table(selected):
        return {opp:{name:{k:float(np.mean([r[name][k] for r in selected if r["opponent"]==opp])) for k in ("nll","top1")}
                      for name in names} for opp in defenders}
    scores = table(rows)
    delta = lambda t,k,j:np.mean([t[o]["mixed"][k]-t[o][j][k] for o in defenders])
    clusters = components(rows)
    rng = np.random.default_rng(206161813)
    samples = []
    for indices in rng.integers(len(clusters),size=(4000,len(clusters))):
        pick = [rows[i] for group in indices for i in clusters[group]]
        if len({r["opponent"] for r in pick})==len(defenders):
            t = table(pick)
            samples.append([delta(t,"nll",name) for name in names[:2]])
    exposures = {name:sum(r[name]["exposure"] for r in rows) for name in names}
    games = Counter(r["opponent"] for r in rows)
    gate = (len(games)==3 and min(games.values())>=8 and all(delta(scores,"nll",j)<0 for j in names[:2])
            and delta(scores,"top1","original")>0 and exposures["mixed"]<=min(exposures.values()))
    return dict(games=games,decisions=sum(r["original"]["choices"] for r in rows),byDefender=scores,
                exposureCounts=exposures,groups=len(clusters),groupSizes=list(map(len,clusters)),
                pairedNllDifferences95VsOriginalHard=np.quantile(samples,[.025,.975],axis=0).tolist() if len(clusters)>1 and samples else None,
                qualifiedForFreshGames=bool(gate))


def main(review_frozen):
    p = read(PLAN)
    torch.set_num_threads(4)
    torch.manual_seed(p["seed"])
    with compute_slot(p["id"]):
        out = ROOT/"results"/p["id"]
        if review_frozen:
            assert read(out/"protocol.json")==p and not (out/"review.json").exists()
        else:
            out.mkdir(exist_ok=False)
            save(out/"protocol.json",p)
        games,openings,seeds = source_histories(p)
        w = ROOT/p["parent"]
        assert sha(w)==p["parentSha256"]
        data = ROOT/p["anchors"]
        assert sha(data/"train.npz")==read(data/"review.json")["splits"]["train"]["sha256"]
        anchor = Dataset(data/"train.npz","cpu")
        original = torch.load(w,map_location="cpu",weights_only=True)
        if review_frozen:
            frozen = read(out/"frozen.json")
            assert frozen["protocol"]==sha(PLAN) and frozen["original"]==sha(w)
            assert all(sha(out/(arm+".pt"))==row["sha256"] for arm,row in frozen["checkpoints"].items())
        else:
            configs = {arm:fit(p,arm,original,anchor,games,out) for arm in ("hard","mixed")}
            assert configs["hard"]["sampleHash"]==configs["mixed"]["sampleHash"]
            save(out/"frozen.json",dict(checkpoints=configs,original=sha(w),code=sha(Path(__file__)),protocol=sha(PLAN)))
        models = {}
        for name in ("original","hard","mixed"):
            model = Apprentice().eval()
            state = original if name=="original" else torch.load(out/(name+".pt"),map_location="cpu",weights_only=True)
            model.load_state_dict(state)
            models[name] = model
        rows = []
        for g,opening,examples in heldout(p,openings,seeds):
            rows.append(dict(id=g["id"],opponent=g["opponent"],seed=g["seed"],opening=opening,
                             **{name:metrics(model,examples) for name,model in models.items()}))
        save(out/"heldout.json",rows)
        report = summarize(rows)
        report["reviewCodeSha256"] = sha(Path(__file__))
        save(out/"review.json",report)
        print(json.dumps(report))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--review-frozen",action="store_true")
    main(parser.parse_args().review_frozen)
