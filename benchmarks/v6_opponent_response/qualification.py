"""Qualify a fixed response model on an independent panel of released-v6 decisions."""
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_reply_policy.fit import private_features

MODEL = ROOT/"results/local-v6-private-reply-risk-2026-11-21-v1/model.json"
PANEL = ROOT/"results/sketch5-v6-white-opening-replication-2026-11-21-v1"
OUT = ROOT/"results/local-v6-opponent-response-2026-11-21-v1"
FROZEN = "results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain"

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inspect(folder):
    spec = json.loads((folder/"spec.json").read_bytes())
    side = spec["color"] == "black"  # the archived opponent's seat
    seat = "white" if side else "black"
    receipt = json.loads((folder/"receipt.json").read_bytes())
    argv = receipt["commands"][int(not side)]
    assert argv[argv.index("--brain")+1].endswith("/"+FROZEN)
    assert argv[argv.index("--rounds")+1] == "0" and receipt["clock"] == [180,2]
    w = np.asarray(json.loads(MODEL.read_bytes())["private"])
    frames = json.loads(gzip.decompress((folder/"replay.json.gz").read_bytes()))["frames"]
    tracker = ObservationTracker(side)
    last = None
    counts = np.zeros((2,3), dtype=int)
    parity_cases = []
    for i, frame in enumerate(frames[:-1]):
        view = frame[seat]
        tracker.observe(view)
        if (i%2==0) != side:
            continue
        menu = sorted(tracker.legal_moves(),key=lambda a:a.uci())
        before = tracker.previous or view
        played = chess.Move.from_uci(frames[i+1]["move"])
        assert played in menu
        if len(menu)>1 and all(view[m.to_square].lower()!="k" for m in menu):
            x = private_features(view,before,last,side,menu)
            for mode in (0,1):
                # On fresh branches the prior move destination can be unknown.
                logits = x[:,:26]@w[:26] if mode==0 else x@w
                probs = np.exp(logits-logits.max())
                probs /= probs.sum()
                k = int(np.argmax(probs))
                counts[mode] += (1,probs[k]>=.45,probs[k]>=.45 and menu[k]==played)
                if i%13==0 and len(parity_cases)<4:
                    parity_cases.append(dict(view=view,before=before,side=side,
                        previous=last.to_square if mode and last else -1,menu=[m.uci() for m in menu],
                        expected=probs.tolist()))
        tracker.record_move(played)
        last=played
    return dict(id=spec["id"],seed=spec["seed"],counts=counts.tolist(),fixtures=parity_cases,
                replay=digest(folder/"replay.json.gz"),receipt=digest(folder/"receipt.json"))

def main():
    with compute_slot("Verify the private opponent response policy"):
        OUT.mkdir(exist_ok=False)
        folders=sorted((PANEL/"match").iterdir())
        assert len(folders)==100
        with ProcessPoolExecutor(max_workers=6) as pool:
            rows=list(pool.map(inspect,folders))
        seeds=sorted({r["seed"] for r in rows})
        assert len(seeds)==25
        groups=np.asarray([np.sum([r["counts"] for r in rows if r["seed"]==s],axis=0) for s in seeds])
        draws=np.random.default_rng(741029).integers(len(seeds),size=(5000,len(seeds)))
        thresholds=[]
        for i in (0,1):
            total,selected,correct=groups.sum(axis=0)[i]
            sampled=groups[draws].sum(axis=1)[:,i,:]
            interval=np.quantile(sampled[:,2]/np.maximum(sampled[:,1],1),[.025,.975])
            games=sum(r["counts"][i][1]>0 for r in rows)
            thresholds.append(dict(total=int(total),selected=int(selected),correct=int(correct),games=games,
                accuracy=float(correct/max(selected,1)),paired95=interval.tolist(),
                passes=bool(selected>=100 and games>=20 and selected>=.05*total and correct>=.45*selected and interval[0]>1/3)))
        (OUT/"summary.json").write_text(json.dumps(dict(model=digest(MODEL),games=100,
            unavailableLastMove=thresholds[0],availableLastMove=thresholds[1],
            qualified=all(t["passes"] for t in thresholds)),indent=2)+"\n")
        with (OUT/"examples.jsonl").open("w") as f:
            for row in rows:
                for ex in row.pop("fixtures"):print(json.dumps(ex),file=f)
        (OUT/"panel.json").write_text(json.dumps(rows,indent=2)+"\n")

if __name__=="__main__":
    main()
