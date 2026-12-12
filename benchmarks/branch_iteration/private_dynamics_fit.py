"""Fit the first private-dynamics checkpoint on the two audited trajectory exports."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from research.private_dynamics import PrivateDynamics

ALPHABET = "?-PNBRQKpnbrqk"
SYMBOLS = np.full(256, 255, dtype=np.uint8)
for i, char in enumerate(ALPHABET):
    SYMBOLS[ord(char)] = i
SWAP = np.array([ALPHABET.index(c.swapcase()) for c in ALPHABET], dtype=np.uint8)
EMPTY = (64, 64, 0)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def action(move, white):
    if move is None:
        return EMPTY
    def square(text):
        return (ord(text[0])-97 + (int(text[1])-1)*8) ^ (0 if white else 56)
    return square(move[:2]), square(move[2:4]), (" qrbn".index(move[4]) if len(move)==5 else 0)


def encode(row, prefix):
    white = prefix["side"] == "white"
    views = prefix["observations"] + [event[1] for event in row["events"]]
    tokens = SYMBOLS[np.frombuffer("".join(views).encode("ascii"), dtype=np.uint8)].reshape(-1, 64)
    assert len(tokens) == len(views) and tokens.max() < 14
    if not white:
        tokens = SWAP[tokens[:, np.arange(64)^56]]
    moves = [prefix["ownMoves"].get(str(i)) for i in range(len(prefix["observations"])-1)]
    begin = len(moves)
    moves.extend(e[0] for e in row["events"])
    assert all((m is not None) == ((i % 2 == 0) == white) for i,m in enumerate(moves))
    previous = np.asarray([EMPTY] + [action(m, white) for m in moves], dtype=np.uint8)
    first = begin if ((begin % 2 == 0) == white) else begin+1
    if first == len(moves):
        return None
    assert first < len(moves)
    return tokens, previous, first, row["points"]


def load_data(folder, split=None):
    meta = json.loads((folder / "manifest.json").read_text())
    archive = folder / "private-trajectories.jsonl.gz"
    prefix_file = folder / "private-prefixes.json"
    assert digest(archive)==meta["trajectoriesSha256"] and digest(prefix_file)==meta["prefixesSha256"]
    prefixes = json.loads(prefix_file.read_text())
    groups = defaultdict(list)
    with gzip.open(archive,"rt") as rows:
        for line in rows:
            row = json.loads(line)
            if split and row["split"] != split:
                continue
            record = encode(row, prefixes[row["prefix"]])
            if record is not None:
                groups[row["group"]].append(record)
    return list(groups.values())


def batch(sources, count, window, rng):
    obs = np.zeros((count,window,64),dtype=np.int64)
    previous = np.zeros((count,window,3),dtype=np.int64)
    lengths, actions, next_views, stops, scores = [],[],[],[],[]
    for i in range(count):
        groups = sources[i % len(sources)]
        views, moves, first, points = rng.choice(rng.choice(groups))
        t = rng.randrange(first,len(views)-1,2)
        start = max(0,t+1-window)
        length = t+1-start
        obs[i,:length] = views[start:t+1]
        previous[i,:length] = moves[start:t+1]
        lengths.append(length)
        actions.append(moves[t+1])
        # If our own move ends the game, the final view is absorbing.
        last = len(views)-1
        next_views.append(views[[t+1,min(t+2,last)]])
        stops.append(float(t+2>=last))
        scores.append(points)
    assert np.asarray(actions)[:,:2].max()<64
    return tuple(torch.as_tensor(np.asarray(x),dtype=torch.long) for x in (
        obs,previous,lengths,actions,next_views)) + (torch.tensor(stops),torch.tensor(scores,dtype=torch.float32))


def run(path):
    plan = json.loads(path.read_text())
    out = ROOT / plan["output"]
    if out.exists():
        raise FileExistsError(out)
    public = ROOT / plan["publicCorpus"]
    actors = ROOT / plan["interventions"]
    train = [load_data(public,"train"),load_data(actors)]
    validation = load_data(public,"validation")
    seed = plan["seed"]
    rng = random.Random(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(2)
    model = PrivateDynamics(plan["hidden"],plan["chanceOutcomes"])
    optimizer = torch.optim.AdamW(model.parameters(),lr=plan["learningRate"])
    held = batch([validation],256,plan["historyPlies"],random.Random(seed+1))
    with torch.no_grad():
        _, initial = model.loss(*held)
    for step in range(plan["steps"]):
        sample = batch(train, plan["batch"], plan["historyPlies"], rng)
        loss, _ = model.loss(*sample)
        assert loss.isfinite()
        optimizer.zero_grad()
        loss.backward()
        assert torch.nn.utils.clip_grad_norm_(model.parameters(),5,error_if_nonfinite=True).isfinite()
        optimizer.step()
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "study"
        folder.mkdir()
        ckpt = folder / "private-dynamics.pt"
        torch.save(model.state_dict(),ckpt)
        restore = PrivateDynamics(plan["hidden"],plan["chanceOutcomes"])
        restore.load_state_dict(torch.load(ckpt,weights_only=True))
        with torch.no_grad():
            _, final = model.loss(*held)
            score, reproduced = restore.loss(*held)
            assert score.isfinite() and torch.equal(final,reproduced)
            obs, prev, lens, move, future, term, points = held
            state = model.encode(obs,prev,lens)
            weights, _, _, value = model.branches(state,move)
            assert torch.allclose(weights.exp().sum(-1), torch.ones(len(weights)))
            assert torch.all((0<=value)&(value<=1))
            # Padded observations following the decision boundary cannot affect the state.
            changed = obs.clone()
            changed[torch.arange(obs.shape[1])[None,:]>=lens[:,None]] = 13
            assert torch.equal(state,model.encode(changed,prev,lens))
        receipt = dict(purpose=plan["scope"], steps=plan["steps"], sampledTrainingTurns=plan["steps"]*plan["batch"],
                       familyCounts=dict(publicTrain=len(train[0]),branchTrain=len(train[1]),publicValidation=len(validation)),
                       metrics=["jointViewAndTerminationNLLPerLabel","behaviorCrossEntropy","valueMSE","terminationBCE"],
                       validationTurns=len(lens),initial=initial.tolist(),final=final.tolist(),
                       checkpointSha256=digest(ckpt),sourceHashes={str(p.relative_to(ROOT)):digest(p) for p in (
                           Path(__file__),ROOT / "research/private_dynamics.py",path,public/"manifest.json",actors/"manifest.json")},
                       torch=torch.__version__,device="cpu",liveGames=0,testSplitEvaluated=False)
        (folder / "review.json").write_text(json.dumps(receipt,indent=2)+"\n")
        folder.rename(out)
        print(json.dumps(receipt))


if __name__ == "__main__":
    with compute_slot("developmental stochastic private-dynamics fit"):
        run(Path(sys.argv[1]).resolve())
