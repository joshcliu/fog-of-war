"""Fit a competing-outcome forecast to V6-era normal games and seal a held-out comparison."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from collections import Counter, defaultdict

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot

BASE = ROOT / "results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources"
OUT = ROOT / "results/local-v6-king-horizon-2026-11-21-v1"
TRAIN = ("phase-clock-50", "belief-parallel-playing", "opponent-response",
         "white-opening-replication", "opening-posterior", "entry-chance", "common-action")
TEST = "opportunity-spread"
CLASSES = {"1-0": 1, "0-1": 2, "1/2-1/2": 3}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, data):
    with (OUT / name).open("x") as stream:
        print(json.dumps(data, indent=2, allow_nan=False), file=stream)


def inventory(name):
    folder = ROOT / f"results/sketch5-v6-{name}-2026-11-21-v1"
    fixtures = folder / "match-fixtures.json"
    if not fixtures.exists():
        fixtures = folder / "fixtures.json"
    assert (folder / "match-summary.json").exists() or (folder / "summary.json").exists()
    for spec in json.loads(fixtures.read_bytes()):
        path = folder / "match" / spec["id"] / "replay.json.gz"
        game = json.loads(gzip.decompress(path.read_bytes()))
        assert game["timeControl"] == {"baseSeconds": 180, "incrementSeconds": 2}
        moves = [f["move"] for f in game["frames"][1:]]
        yield dict(path=str(path.relative_to(ROOT)), pin=sha(path), panel=name, seed=spec["seed"],
                   opening=" ".join(moves[:8]), full=hashlib.sha256(" ".join(moves).encode()).hexdigest(),
                   failed=bool(game.get("failedSide")), plies=len(moves))


def extract(rows):
    blocks = []
    for row in rows:
        game = json.loads(gzip.decompress((ROOT / row["path"]).read_bytes()))
        frames = game["frames"][1:]
        raw = subprocess.run([OUT / "extract"], input=" ".join(f["move"] for f in frames)+"\n",
                             capture_output=True, text=True, check=True).stdout.splitlines()
        assert len(raw) == len(frames)+1 and raw[-1] == "END"
        x = []
        for i, (line, frame) in enumerate(zip(raw[:-1], frames, strict=True)):
            diagram, white, black, *fields = line.split()
            assert (diagram,white,black) == (frame["board"],frame["white"],frame["black"])
            if i+1 < len(frames):
                x.append(np.array(fields, dtype=float).reshape(2,21))
        y = np.zeros(len(x),dtype=int)
        y[-6:] = CLASSES[game["result"]]
        blocks.append((row, np.array(x), y))
    return blocks


def arrays(blocks):
    x = np.concatenate([x for _,x,_ in blocks])
    y = np.concatenate([y for _,_,y in blocks])
    weights = np.concatenate([np.full(len(y),1/len(y)) for _,_,y in blocks]) / len(blocks)
    return x, y, weights


def inputs(x, width):
    # Symmetric attack logits. Both sides share the same turn convention.
    return (np.ascontiguousarray(x[:,0,:width]), np.ascontiguousarray(x[:,1,:width]),
            np.ascontiguousarray(x[:,0,[0,3,4]]))


def predict(z, w):
    white,black,draw=z
    v=w[:-3]
    logits=np.column_stack((np.zeros(len(white)),white@v,black@v,draw@w[-3:]))
    exp=np.exp(logits-logits.max(axis=1,keepdims=True))
    return exp/exp.sum(axis=1,keepdims=True)


def train(x,y,weights,width):
    z=inputs(x,width)
    target=np.eye(4)[y]
    w=np.zeros(width+3)
    m=np.zeros_like(w)
    v=np.zeros_like(w)
    penalize=np.ones_like(w)
    penalize[[0,width]]=0
    for step in range(1,401):
        residual=(predict(z,w)-target)*weights[:,None]
        grad=np.r_[z[0].T@residual[:,1]+z[1].T@residual[:,2],z[2].T@residual[:,3]]
        grad+=.0001*penalize*w
        m=.9*m+.1*grad
        v=.999*v+.001*grad*grad
        w-=.035*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
    return w


def grade(blocks, models):
    openings=defaultdict(list)
    events=Counter()
    calibration=[]
    for row,x,y in blocks:
        scores=[]
        for model in models:
            probs=predict(inputs(x,len(model)-3),model)
            scores.append([np.square(probs-np.eye(4)[y]).sum(axis=1).mean(),
                           -np.log(probs[np.arange(len(y)),y]).mean()])
        openings[row["opening"]].append(scores)
        events.update(map(int,y))
        calibration.append([float((probs[:,1]-probs[:,2]).mean()),float(((y==1)*1.-(y==2)*1.).mean())])
    a=np.stack([np.mean(items,axis=0) for items in openings.values()])
    gain=a[:,0,0]-a[:,1,0]
    rng=np.random.default_rng(2200731)
    ci=np.quantile(gain[rng.integers(len(a),size=(10000,len(a)))].mean(axis=1),[.025,.975])
    brier,loss=a.mean(axis=0).T
    return dict(games=len(blocks),openings=len(a),positions=sum(events.values()),classCounts=dict(events),
                brier=brier.tolist(),logLoss=loss.tolist(),brierReduction=float(gain.mean()),paired95=ci.tolist(),
                signedForecastAndObservedPerGame=np.mean(calibration,axis=0).tolist(),
                passed=bool(len(a)>=20 and ci[0]>0 and loss[1]<loss[0]))


def main():
    OUT.mkdir(exist_ok=False)
    subprocess.run(["c++","-std=c++17","-O3","-I",BASE,HERE/"extract.cpp","-o",OUT/"extract"],check=True)
    test=list(inventory(TEST))
    train_rows=[r for p in TRAIN for r in inventory(p)]
    forbidden={r["opening"] for r in test}
    seeds={r["seed"] for r in test}
    excluded=Counter()
    def select(rows,training):
        seen=set()
        selected=[]
        for r in rows:
            if r["failed"] or r["plies"]<2: why="forfeit-or-too-short"
            elif training and (r["opening"] in forbidden or r["seed"] in seeds): why="held-out-opening-or-seed"
            elif r["full"] in seen: why="duplicate-trajectory"
            else:
                seen.add(r["full"])
                selected.append(r)
                continue
            excluded[("train-" if training else "test-")+why]+=1
        return selected
    training=select(train_rows,True)
    testing=select(test,False)
    save("inventory.json",dict(train=training,test=testing,exclusions=dict(excluded)))
    blocks=extract(training)
    x,y,weights=arrays(blocks)
    models=[train(x,y,weights,k) for k in (5,21)]
    save("model.json",dict(models=[w.tolist() for w in models],games=len(training),positions=len(x),
                           classes=["live","white wins","black wins","draw"],classCounts=np.bincount(y,minlength=4).tolist(),
                           inputs=sha(OUT/"inventory.json"),features=sha(HERE/"geometry.hpp"),
                           extractor=sha(OUT/"extract"),fit=sha(Path(__file__)),design=sha(HERE/"design.md")))
    result=grade(extract(testing),models)
    save("held-out.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    with compute_slot("Fit and grade six-ply V6 outcome model"):
        main()

