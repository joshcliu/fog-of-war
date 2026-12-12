"""Seal action pairs, private prefixes and family splits before collecting returns."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys
import warnings

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.correction_returns.public_shortlist import private_pair, Prior, Stream
from benchmarks.correction_returns.shortlist_value import assign_splits, features, OPPONENTS
from benchmarks.public_policy.learning_data import encode
from benchmarks.public_policy.learning_model import Policy
from benchmarks.submission_composition.study import read, save, sha

DESIGN = "benchmarks/plans/public-shortlist-value-design-2026-11-14.json"


class CheckedPrior:
    def __init__(self, path):
        torch.set_num_threads(1)
        self.portable = Prior(path)
        self.reference = Policy("current").eval().double()
        weights = read(path)["weights"]
        self.reference.load_state_dict({k:torch.tensor(v,dtype=torch.float64) for k,v in weights.items()})
        self.max_error = 0.
        self.calls = 0

    def __call__(self, feature):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            probs = self.portable(feature)
        x, moves, info = encode(feature)
        with torch.inference_mode():
            y = self.reference(torch.from_numpy(x).double()[None],torch.from_numpy(moves).long()[None],
                torch.from_numpy(info).double()[None],torch.ones((1,len(moves)), dtype=torch.bool))[0]
        reference = dict(zip(feature["legal"], y.tolist(), strict=True))
        assert torch.isfinite(y).all() and set(reference)==set(probs)
        err = max(abs(reference[m]-probs[m]) for m in reference)
        assert err < 1e-5
        for p in (probs, reference):
            assert all(0<=v<=1 for v in p.values())
        assert min(probs,key=lambda m:(-probs[m],m)) == min(reference,key=lambda m:(-reference[m],m))
        self.max_error = max(self.max_error,err)
        self.calls += 1
        return probs


def find_parent(folder, spec, prior, counts):
    frames = read(folder/"replay.json")["frames"]
    with (folder/"candidate.jsonl").open() as handle:
        metrics = [json.loads(line) for line in handle]
    rows = {r["ply"]:r for r in metrics}
    assert len(rows)==len(metrics)
    side = spec["color"]
    stream = Stream(side)
    for ply, frame in enumerate(frames[:-1]):
        feature = stream.observe(frame[side],frame["clocks"][int(side=="black")])
        if feature is None:
            continue
        row = rows.pop(ply)
        assert row["move"]==frames[ply+1]["move"] and row["move"] in feature["legal"]
        assert abs(row["inputClockSeconds"]-feature["clock"])<1e-5
        pair = private_pair(row,feature,prior,counts)
        if pair:
            # Opposing moves are used only by the referee when restoring the sealed position.
            private = dict(side=side,observations=[f[side] for f in frames[:ply+1]],
                ownMoves={str(i):frames[i+1]["move"] for i in range(ply) if (i%2==0)==(side=="white")})
            transcript = hashlib.sha256(json.dumps(private,sort_keys=True).encode()).hexdigest()
            return dict(originGame=spec["id"],originSeed=spec["seed"],originOpponent=spec["opponent"],
                        side=side,ply=ply,transcript=transcript,actions=[pair["original"],pair["alternative"]],
                        privateFeatures=features(pair),pair=pair)
        stream.record(row["move"])
    assert not rows


def freeze_prefix(folder, case, destination):
    frames = read(folder/"replay.json")["frames"][:case["ply"]+2]
    prefix = []
    for i,(a,b) in enumerate(zip(frames,frames[1:])):
        clock = a["clocks"][i%2]
        elapsed = clock + 2. - b["clocks"][i%2]
        assert 0 <= elapsed < clock
        prefix.append(dict(move=b["move"],elapsed=elapsed))
    assert prefix[-1]["move"]==case["actions"][0]
    save(destination/"prefix.json",prefix[:-1])
    for seat,side in enumerate(("white","black")):
        save(destination/(side+"-private.json"),dict(side=side,observations=[f[side] for f in frames[:-1]],
             ownMoves={str(i):e["move"] for i,e in enumerate(prefix[:-1]) if i%2==seat},clock=frames[-2]["clocks"][seat]))
    case.update(rootSeconds=prefix[-1]["elapsed"],replaySha=sha(folder/"replay.json"))
    board,_,_,_ = position(dict(discovery=str(destination.parent.relative_to(ROOT))),case)
    from referee import fow_moves
    assert set(case["actions"]) <= {m.uci() for m in fow_moves(board)}


def main():
    d = read(ROOT/DESIGN)
    origin_plan_name = "benchmarks/plans/"+d["origins"]+".json"
    origin = read(ROOT/origin_plan_name)
    src = ROOT/origin["output"]
    assert read(src/"protocol.json")==origin and not read(src/"terminal.json")["failed"]
    gate = read(src/"gate.json")
    assert gate["completed"] and gate["releaseIntegrityPassed"] and gate["archiveSha256"]==origin["archiveSha256"]
    assert read(src/"inputs-before.json")==read(src/"inputs-after.json")
    assert read(src/"startup-audit.json")["initializations"]==156 and read(src/"startup-audit.json")["passed"]
    menu = read(ROOT/d["menu"])
    assert sha(ROOT/menu["model"]) == origin["remoteHashes"][menu["model"]]
    assert all(sha(ROOT/k)==v for k,v in origin["hashes"].items() if k in (
        d["menu"], "benchmarks/correction_returns/public_shortlist.py","benchmarks/correction_returns/verify_public_shortlist.py"))
    prior = CheckedPrior(ROOT/menu["model"])
    split = assign_splits(origin["games"])
    assert len(split)==36 and len(origin["games"])==78
    parents, counts, input_pins = [], Counter(), {}
    for name in ("gate.json","terminal.json","startup-audit.json","protocol.json","inputs-before.json","inputs-after.json"):
        p=src/name
        input_pins[str(p.relative_to(ROOT))]=sha(p)
    for g in origin["games"]:
        folder = src/g["id"]/"game"
        assert read(folder/"spec.json")==g
        audit=read(folder/"audit.json")
        assert audit["passed"] and not read(folder/"summary.json")["failure"]
        for name in ("spec.json","summary.json","audit.json","replay.json","candidate.jsonl"):
            p=folder/name
            input_pins[str(p.relative_to(ROOT))]=sha(p)
        if g["stage"]=="population":
            c=find_parent(folder,g,prior,counts)
            if c:
                c["split"]=split[g["opponent"],g["seed"]]
                parents.append(c)
    partitions=defaultdict(set)
    for c in parents:
        partitions[c["transcript"]].add(c["split"])
    excluded=[c["originGame"] for c in parents if len(partitions[c["transcript"]])>1]
    parents=[c for c in parents if c["originGame"] not in excluded]
    families={(c["originOpponent"],c["originSeed"]) for c in parents}
    colors=Counter(c["side"] for c in parents)
    by_opponent=Counter(c["originOpponent"] for c in parents)
    passed=len(families)>=24 and min(colors["white"],colors["black"])>=8 and len(by_opponent)==3
    out=ROOT/"results/local-prospective-shortlist-2026-11-14-v1"
    out.mkdir(exist_ok=False)
    save(out/"input-pins.json",input_pins)
    save(out/"gate.json",dict(passed=passed,games=72,safetyGames=6,parents=len(parents),families=len(families),
         colors=colors,opponents=by_opponent,excludedTranscripts=excluded,splitCases=Counter(c["split"] for c in parents),
         modelCalls=prior.calls,maxModelError=prior.max_error,menuChecks=counts,modelSha=sha(ROOT/menu["model"])))
    if not passed:
        return
    previous=read(ROOT/d["previous"])
    cases,jobs={},[]
    for i,c in enumerate(parents):
        c.update(index=i,id=f"parent-{i:03d}")
        freeze_prefix(src/c["originGame"]/"game",c,out/c["id"])
        cases[str(i)]=c
        for repeat in range(4):
            for oi,o in enumerate(OPPONENTS):
                seed=2201110000+32*i+4*repeat+2*oi
                for action in (0,1):
                    jobs.append(dict(parent=i,opponent=o,repeat=repeat,action=action,seed=seed))
    random.Random(2201119000).shuffle(jobs)
    for i,j in enumerate(jobs):
        j["index"]=i
    hashes=dict(previous["hashes"])
    for path in (DESIGN,d["previous"],d["menu"],origin_plan_name,menu["model"],
                 "scripts/remote_shortlist_value.py","scripts/learning/shortlist_value_worker.py",
                 "benchmarks/correction_returns/shortlist_study.py","benchmarks/correction_returns/shortlist_value.py",
                 "benchmarks/correction_returns/audit_shortlist_value.py",
                 "benchmarks/correction_returns/public_shortlist.py",str(Path(__file__).relative_to(ROOT)),
                 "benchmarks/public_prior/inference.py","benchmarks/public_policy/private_stream.py",
                 "benchmarks/public_policy/learning_data.py","benchmarks/public_policy/learning_model.py"):
        hashes[path]=sha(ROOT/path)
    for file in out.rglob("*.json"):
        hashes[str(file.relative_to(ROOT))]=sha(file)
    base={k:previous[k] for k in ("rosterPlan","payload","python","nativePython","resources","gpus",
                                  "maxSuffixPlies","wallSeconds","branchWallSeconds","resourceProfile")}
    # The original study's 307 hashes also include its own server-side historical inputs.
    remote=dict(previous["remoteHashes"],**input_pins)
    plan=dict(base,id=d["study"],registeredAt=datetime.now(timezone.utc).isoformat(),status="registered",
        runner="benchmarks/correction_returns/shortlist_study.py",output="results/"+d["study"],
        discovery=str(out.relative_to(ROOT)),design=DESIGN,hashes=hashes,remoteHashes=remote,cases=cases,jobs=jobs)
    save(ROOT/"benchmarks/plans"/(d["study"]+".json"),plan)
    print(out,len(parents),len(jobs),colors,by_opponent,flush=True)


if __name__=="__main__":
    with compute_slot("select and freeze private prospective action pairs"):
        main()
