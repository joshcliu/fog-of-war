"""Train and export both heads of the full-menu search player on private histories."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import random
import sys

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
sys.path.append(str(ROOT / "results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated/runtime/site-packages"))
from uniform_random import ObservationTracker
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import ACTIONS, FEATURES, Player, move_features, private_view, state_features


def extract(row, prefix, rng):
    white = prefix["side"] == "white"
    tracker = ObservationTracker(white)
    memory = np.zeros(64, dtype=np.uint8)
    prefix_size = len(prefix["observations"])
    events = row["events"]
    candidates = [i for i, e in enumerate(events) if e[0] is not None and (i > 0 or "branch" not in row)]
    selected = set(rng.sample(candidates, min(10, len(candidates))))
    views = prefix["observations"] + [e[1] for e in events]
    moves = [prefix["ownMoves"].get(str(i)) for i in range(prefix_size - 1)] + [e[0] for e in events]
    examples = []
    for ply, text in enumerate(views[:-1]):
        view = private_view(text, white)
        memory = np.where(view, view, memory)
        tracker.observe(text)
        move = moves[ply]
        if ply + 1 - prefix_size in selected:
            menu = list(tracker.legal_moves())
            chosen = menu.index(chess.Move.from_uci(move))
            flip = 0 if white else 56
            fr = np.array([m.from_square ^ flip for m in menu])
            to = np.array([m.to_square ^ flip for m in menu])
            promotion = np.array([m.promotion - 1 if m.promotion else 0 for m in menu])
            features = move_features(view, fr, to, promotion).astype(np.int16)
            state = state_features(view, memory, True, ply)[0]
            successor = private_view(views[ply+1], white)
            after = state_features(successor, np.where(successor, successor, memory), False, ply+1)[0]
            examples.append((state, features, chosen, row["points"], after, ply+1 < len(moves)))
        if move:
            tracker.record_move(chess.Move.from_uci(move))
    return examples


def corpus(folder, public, seed):
    manifest = read(folder / "manifest.json")
    gzip_file, prefix_file = folder / "private-trajectories.jsonl.gz", folder / "private-prefixes.json"
    assert sha(gzip_file) == manifest["trajectoriesSha256"] and sha(prefix_file) == manifest["prefixesSha256"]
    prefixes = read(prefix_file)
    held = set(sorted(manifest.get("branchesByGroup", {}))[::5])
    groups = {"train": defaultdict(list), "validation": defaultdict(list)}
    with gzip.open(gzip_file, "rt") as stream:
        for line in stream:
            row = json.loads(line)
            group = row["group"]
            split = row["split"] if public else "validation" if group in held else "train"
            if split not in groups:
                continue
            identifier = (group, row["prefix"], row.get("game",row.get("branch")), seed)
            rng = random.Random(hashlib.sha256(repr(identifier).encode()).digest())
            examples = extract(row, prefixes[row["prefix"]], rng)
            if examples:
                groups[split][group].extend(examples)
    assert not set(groups["train"]) & set(groups["validation"])
    return groups


class Network(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.state = nn.Parameter(torch.randn(FEATURES, width) * .12)
        self.bias = nn.Parameter(torch.zeros(width))
        self.moves = nn.Parameter(torch.randn(ACTIONS, width) * .08)
        self.offset = nn.Parameter(torch.zeros(ACTIONS))
        self.value = nn.Parameter(torch.randn(width) * .05)
        self.valueBias = nn.Parameter(torch.zeros(()))

    def forward(self, x, a, mask, nxt):
        h = torch.tanh(self.state[x].sum(1) / 8 + self.bias)
        after = torch.tanh(self.state[nxt].sum(1) / 8 + self.bias)
        logits = (self.moves[a].sum(2) * h[:,None]).sum(2) / 4 + self.offset[a].sum(-1)
        return logits.masked_fill(~mask, -1e8), h @ self.value + self.valueBias, after @ self.value + self.valueBias


def batch(rows):
    longest = max(len(r[1]) for r in rows)
    a = np.zeros((len(rows),longest,4), dtype=np.int64)
    mask = np.zeros((len(rows),longest),dtype=bool)
    for i, row in enumerate(rows):
        n = len(row[1])
        a[i,:n] = row[1]
        mask[i,:n] = True
    return (torch.tensor(np.stack([r[0] for r in rows])), torch.from_numpy(a), torch.from_numpy(mask),
            torch.tensor([r[2] for r in rows]), torch.tensor([r[3] for r in rows],dtype=torch.float32),
            torch.tensor(np.stack([r[4] for r in rows])), torch.tensor([r[5] for r in rows]))


def draw(groups, n, rng):
    return [rng.choice(rng.choice(groups)) for _ in range(n)]


@torch.inference_mode()
def assess(model, rows, baseline):
    totals = np.zeros(6)
    for start in range(0, len(rows), 128):
        x,a,mask,y,points,nxt,live = batch(rows[start:start+128])
        logits,v,_ = model(x,a,mask,nxt)
        top = logits.argsort(-1,descending=True)
        totals += [F.cross_entropy(logits,y,reduction="sum").item(), mask.sum(1).float().log().sum().item(),
                   (top[:,0]==y).sum().item(), (top[:,:3]==y[:,None]).any(1).sum().item(),
                   ((v.sigmoid()-points)**2).sum().item(), ((baseline-points)**2).sum().item()]
    return dict(zip(("moveLogLoss","uniformLogLoss","top1","top3","pointsMSE","constantMSE"),
                    (totals/len(rows)).tolist(),strict=True))


def run(path):
    p = read(path)
    out = ROOT/p["fitOutput"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    seed = p["seed"]
    rng = random.Random(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(3)
    corpora = [corpus(ROOT/f, i==0, seed) for i,f in enumerate(p["training"])]
    info = [{s:dict(groups=len(g), decisions=sum(map(len,g.values()))) for s,g in corpus.items()} for corpus in corpora]
    save(out/"dataset.json",info)
    print(json.dumps(info),flush=True)
    train = [list(g["train"].values()) for g in corpora]
    # Equal-source, equal-family mean corresponding to the minibatch distribution.
    base = float(np.mean([np.mean([np.mean([r[3] for r in fam]) for fam in source]) for source in train]))
    model = Network(p["hidden"])
    opt = torch.optim.AdamW(model.parameters(), lr=.002)
    for step in range(p["steps"]):
        rows = [r for source in train for r in draw(source,p["batch"]//2,rng)]
        x,a,mask,y,points,nxt,live = batch(rows)
        logits,v,nv = model(x,a,mask,nxt)
        loss = F.cross_entropy(logits,y) + F.binary_cross_entropy_with_logits(v,points)
        if live.any():
            loss += F.binary_cross_entropy_with_logits(nv[live],points[live])
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(),5,error_if_nonfinite=True)
        opt.step()
    result = {}
    for name, data in zip(("public","branches"),corpora,strict=True):
        result[name] = assess(model,draw(list(data["validation"].values()),4096,random.Random(seed+11)),base)
    checkpoint = out/"player.json"
    save(checkpoint,{n:t.detach().numpy().tolist() for n,t in model.named_parameters()})
    portable = Player(checkpoint)
    with torch.inference_mode():
        x,a,mask,y,points,nxt,live = batch(rows[:32])
        logits,v,_ = model(x,a,mask,nxt)
        states = np.tanh(portable.w["state"][x.numpy()].sum(1)/8 + portable.w["bias"])
        for i in range(len(x)):
            m = mask[i].numpy()
            assert np.max(np.abs(portable.policy(states[i],a[i,m].numpy())-logits[i,m].numpy())) < 2e-5
        assert np.max(np.abs(portable.values(states) - (2*v.sigmoid().numpy()-1))) < 2e-5
    public = result["public"]
    gate = public["moveLogLoss"]<public["uniformLogLoss"] and public["pointsMSE"]<public["constantMSE"]
    receipt = dict(scores=result, passed=gate, portableReload=True, trainMean=base, model=sha(checkpoint),
                   protocol=sha(path), source=sha(Path(__file__)), inference=sha(ROOT/"research/full_menu_player.py"),
                   corpora=[sha(ROOT/f/"manifest.json") for f in p["training"]])
    save(out/"qualification.json",receipt)
    print(json.dumps(receipt),flush=True)


if __name__=="__main__":
    with compute_slot("fit full legal-menu policy and private continuation values"):
        run(Path(sys.argv[1]).resolve())
