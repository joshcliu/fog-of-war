"""Train persistent opponent policies from private contexts available in simulated play."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.on_policy_distillation import opening_hash, components
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation
from research.search_apprentice import Apprentice
from research.joint_history_player import PrivateHistory

PLAN = ROOT/"benchmarks/plans/population-rollout-policies-2026-11-16-v1.json"


def encode(folder, g, replay):
    frames = replay["frames"]
    white = not g["white"]
    seat = "white" if white else "black"
    events = [e for e in replay["protocol"]["events"] if e["side"] == seat]
    views = [e["text"] for e in events if e["direction"] == "input" and len(e["text"]) == 64]
    emitted = [e["text"][5:] for e in events if e["direction"] == "output" and e["text"].startswith("move ")]
    turns = list(range(int(not white),len(frames)-1,2))
    assert emitted == [frames[i+1]["move"] for i in turns]
    assert views == [f[seat] for f in frames[:turns[-1]+1]]
    assert not replay.get("failedSide") and not replay["warnings"] and (folder/"audit.json").is_file()
    history = PrivateHistory(white)
    board = FowBoard()
    rights = []
    rows = []
    for ply,view in enumerate(views):
        rights.append(history.tracker.rights)
        history.observe(view)
        own_turn = board.turn == white
        move = chess.Move.from_uci(frames[ply+1]["move"])
        if own_turn:
            number = ply//2
            if ply >= 8 and number % 4 == 0:
                window = 2 if (number//4)%2 == 0 else 4
                first = ply-window+1
                short = PrivateHistory(white)
                short.tracker.rights = rights[first]
                for i in range(first,ply+1):
                    short.observe(views[i])
                    if i<ply and (i%2==0)==white:
                        short.record_move(chess.Move.from_uci(frames[i+1]["move"]))
                moves = sorted(short.tracker.legal_moves(),key=lambda m:m.uci())
                assert set(moves)==set(history.tracker.legal_moves())==set(fow_moves(board))
                assert observation(board,white)==view and move in moves
                rows.append((short.encode(moves),history.encode(moves),moves.index(move)))
            history.record_move(move)
        board.push(move)
    return rows


def dataset(plan):
    branch = read(ROOT/"results"/plan["comparisons"]/"protocol.json")
    origins = list(branch["cases"].values())
    used_seeds = {c["originSeed"] for c in origins}
    used_openings = {opening_hash([r["move"] for r in read(ROOT/branch["discovery"]/c["id"]/"prefix.json")]) for c in origins}
    parent = read(ROOT/"results/local-private-search-apprentice-data-2026-11-16-v1/sources.json")
    parent_openings = {r["group"] for s in ("public","train") for r in parent[s]}
    parent_seeds = {r["spec"]["seed"] for r in parent["train"]}
    training, test = [], []
    for fitting,names in ((True,plan["training"]),(False,[plan["test"]])):
        skip_seeds = used_seeds | (set() if fitting else parent_seeds)
        skip_openings = used_openings | (set() if fitting else parent_openings)
        collection = training if fitting else test
        for name in names:
            root = ROOT/"results"/name
            for g in read(root/"protocol.json")["games"]:
                if g.get("stage","screen")!="screen" or g["seed"] in skip_seeds:
                    continue
                folder = root/g["id"]/"game"
                replay = read(folder/"replay.json")
                assert replay["timeControl"]=={"baseSeconds":180,"incrementSeconds":2}
                moves = [f["move"] for f in replay["frames"][1:]]
                key = opening_hash(moves)
                if len(moves)<8 or key in skip_openings:
                    continue
                rows = encode(folder,g,replay)
                if rows:
                    record = dict(id=g["id"],study=name,opponent=g["opponent"],seed=g["seed"],
                                  opening=key,decisions=len(rows),replaySha256=sha(folder/"replay.json"))
                    collection.append((record,rows))
        if fitting:
            used_seeds.update(r["seed"] for r,_ in training)
            used_openings.update(r["opening"] for r,_ in training)
    assert not ({r["seed"] for r,_ in training} & {r["seed"] for r,_ in test})
    assert not ({r["opening"] for r,_ in training} & {r["opening"] for r,_ in test})
    return training,test


def tensors(rows, full=False):
    encodings = [r[int(full)] for r in rows]
    actions = np.zeros((len(rows),max(len(a) for _,_,a in encodings),4),dtype=np.int64)
    mask = np.zeros(actions.shape[:2],dtype=bool)
    for i,(_,_,menu) in enumerate(encodings):
        actions[i,:len(menu)] = menu
        mask[i,:len(menu)] = True
    return [torch.from_numpy(np.stack([r[j] for r in encodings])) for j in (0,1)] + [
        torch.from_numpy(actions),torch.from_numpy(mask),torch.tensor([r[2] for r in rows])]


def probabilities(model, data):
    logits,risk,_ = model(*data[:3])
    return model.played(logits,risk,data[3]).log_softmax(dim=1)


def fit(plan, games, original, out):
    styles = plan["population"]
    by_style = {s:[rows for r,rows in games if r["opponent"]==s] for s in styles}
    models,opts = {},{}
    for key in ["pooled",*styles]:
        net = Apprentice()
        net.load_state_dict(original)
        models[key] = net
        opts[key] = torch.optim.AdamW(net.parameters(),lr=plan["lr"],weight_decay=.01)
    rng = np.random.default_rng(plan["seeds"])
    sample = sha256()
    for _ in range(plan["stepsPerStyle"]):
        for style in styles:
            choices = by_style[style]
            draw = [(i,int(rng.integers(len(choices[i])))) for i in rng.integers(len(choices),size=plan["batch"])]
            sample.update(np.array(draw,dtype="<i8").tobytes())
            batch = tensors([choices[i][k] for i,k in draw])
            for key in (style,"pooled"):
                logp = probabilities(models[key],batch)
                loss = torch.nn.functional.nll_loss(logp,batch[-1])
                opts[key].zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(models[key].parameters(),1.,error_if_nonfinite=True)
                opts[key].step()
    checkpoint = {}
    for key,network in models.items():
        target = out/(key+".pt")
        torch.save(network.state_dict(),target)
        checkpoint[key] = sha(target)
    return dict(checkpoints=checkpoint,minibatches=sample.hexdigest())


@torch.inference_mode()
def evaluate(plan,test,models):
    styles = plan["population"]
    records = []
    for game,examples in test:
        scores = defaultdict(list)
        for start in range(0,len(examples),32):
            rows = examples[start:start+32]
            batch = tensors(rows)
            dists = {s:probabilities(model,batch) for s,model in models.items()}
            dists["mixture"] = torch.stack([dists[s] for s in styles]).logsumexp(0)-np.log(len(styles))
            dists["ownType"] = dists[game["opponent"]]
            dists["fullReference"] = probabilities(models["original"],tensors(rows,full=True))
            for name in ("original","pooled","mixture","ownType","fullReference"):
                dist = dists[name]
                scores[name].extend(zip((-dist.gather(1,batch[-1][:,None])).flatten().tolist(),
                                        (dist.argmax(1)==batch[-1]).tolist()))
        records.append(dict(**game,metrics={k:np.mean(v,axis=0).tolist() for k,v in scores.items()}))
    return records


def main():
    plan = read(PLAN)
    spec = read(ROOT/plan["parent"])
    assert sha(ROOT/spec["weights"])==spec["sha256"]
    original = torch.load(ROOT/spec["weights"],map_location="cpu",weights_only=True)
    with compute_slot("fit distinct rollout opponents and evaluate masked reply distributions"):
        torch.set_num_threads(1)
        torch.manual_seed(plan["seeds"])
        out = ROOT/"results"/plan["id"]
        out.mkdir(exist_ok=False)
        training,test = dataset(plan)
        save(out/"families.json",dict(train=[r for r,_ in training],test=[r for r,_ in test]))
        frozen = fit(plan,training,original,out)
        save(out/"frozen.json",dict(**frozen,protocol=sha(PLAN),runner=sha(Path(__file__)),parent=spec["sha256"]))
        models = {}
        for k in ["original","pooled",*plan["population"]]:
            model = Apprentice().eval()
            model.load_state_dict(original if k=="original" else torch.load(out/(k+".pt"),weights_only=True))
            models[k]=model
        rows = evaluate(plan,test,models)
        save(out/"scores.json",rows)
        def means(selected):
            return {s:{k:np.mean([r["metrics"][k] for r in selected if r["opponent"]==s],axis=0).tolist()
                       for k in rows[0]["metrics"]} for s in plan["population"]}
        table = means(rows)
        counts = {s:len({r["opening"] for r in rows if r["opponent"]==s}) for s in plan["population"]}
        success = (min(counts.values())>=8 and all(t["mixture"][0]<t["original"][0] for t in table.values())
                   and np.mean([t["mixture"][0]-t["pooled"][0] for t in table.values()])<0)
        clusters = components(rows)
        rng = np.random.default_rng(plan["seeds"]+1)
        effects = []
        for draw in rng.integers(len(clusters), size=(2000,len(clusters))):
            selection = [rows[i] for j in draw for i in clusters[j]]
            if {r["opponent"] for r in selection}!=set(plan["population"]):
                continue
            t = means(selection)
            effects.append([np.mean([v["mixture"][0]-v[baseline][0] for v in t.values()]) for baseline in ("original","pooled")])
        result = dict(trainingGames=len(training),trainingDecisions=sum(len(d) for _,d in training),testGames=len(rows),
                      testDecisions=sum(r["decisions"] for r in rows),uniqueOpenings=counts,clusters=len(clusters),
                      scores=table,mixtureMinusOriginalAndPooled95=np.quantile(effects,[.025,.975],axis=0).tolist(),
                      passed=bool(success),familiesSha256=sha(out/"families.json"))
        save(out/"review.json",result)
        print(json.dumps(result))


if __name__=="__main__":
    main()
