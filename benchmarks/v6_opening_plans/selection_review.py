"""Recompute the selection rule and its dependence on opponent forfeits from audited receipts."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import gzip
import json
import random
import sys
from zipfile import ZipFile
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import sha,save
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opening_plans.routes import STUDY,LOCAL


def interval(per_seed, games_per_seed):
    rng = random.Random(191126)
    values = [v for _,v in sorted(per_seed.items())]
    reps = sorted(sum(rng.choices(values,k=len(values)))/(len(values)*games_per_seed) for _ in range(10000))
    return [reps[249],reps[9749]]


def check_sources(p):
    local = {}
    for name, digest in (p["hashes"] | p["remoteHashes"]).items():
        path = ROOT/name
        if path.exists():
            assert sha(path)==digest,name
            local[name] = digest
    release = read(ROOT/"results/arena-fogitos-v6-submission-2026-11-19/release.json")
    archive = ROOT/release["archive"]
    assert sha(archive) == release["submission"]["sourceSha256"] == release["archiveSha256"]
    with ZipFile(archive) as z:
        stockfish = sha256(z.read("bin/stockfish14")).hexdigest()
        native = sha256(z.read("bin/brain")).hexdigest()
    assert p["remoteHashes"][p["stockfish"]] == stockfish and p["remoteHashes"][p["reserveBrain"]] == native
    return {"localPins":local, "runtimePinsVerifiedFromSubmittedZip":[native,stockfish]}


def trajectories(rows):
    per_arm=defaultdict(list)
    for row in rows:
        folder=STUDY/"train"/row["id"]
        with gzip.open(folder/"replay.json.gz","rt") as stream:
            accepted=json.load(stream)["frames"][2::2]
        with gzip.open(folder/"black.jsonl.gz","rt") as stream:
            trace=list(map(json.loads,stream))
        assert len(accepted)-1<=len(trace)<=len(accepted)+int(row["failedSide"]=="black")
        played=trace[:len(accepted)]
        assert all(r["move"]==f["move"] for r,f in zip(played,accepted))
        per_arm[row["arm"]].append(played)
    summaries={}
    for arm,games in per_arm.items():
        landmarks={}
        for turn in (3,5,10,20):
            turns=[g[turn-1] for g in games if len(g)>=turn]
            reported=[r["positions"] for r in turns if r.get("positions") is not None]
            landmarks[turn]=dict(reachedWithTrace=len(turns),withPositionCount=len(reported),
                                 medianStates=median(reported) if reported else None,
                                 exactSingleton=sum(r.get("positions")==1 and r.get("approximateBelief") is False for r in turns))
        fallback=[sum(r["decisionSource"]!="search" for r in g) for g in games]
        summaries[arm]=dict(games=len(games),loggedDecisions=sum(map(len,games)),landmarks=landmarks,
                  gamesWithLoggedOverflow=sum(any(r.get("overflowUpdates",0)>0 for r in g) for g in games),
                  gamesWithLoggedFallback=sum(n>0 for n in fallback),loggedFallbackDecisions=sum(fallback))
    return summaries


def main():
    selection = read(STUDY/"selection.json")
    p = read(STUDY/"protocol.json")
    assert p == read(ROOT/"benchmarks/plans"/(STUDY.name+".json"))
    pins = check_sources(p)
    audit_path = max(LOCAL.glob("audit-*.json"),key=lambda f:int(f.stem.split("-")[1]))
    rows = [read(ROOT/f) for f,_,_,_ in read(audit_path)["games"] if Path(f).parent.parent.name=="train"]
    groups = defaultdict(dict)
    for r in rows:
        key = (r["opponent"],r["seed"])
        assert r["arm"] not in groups[key] and r["color"]=="black"
        groups[key][r["arm"]]=r
    opponents=("frozen","adaptive","auxiliary")
    seeds=range(p["trainSeed"],p["trainSeed"]+16)
    assert set(groups)=={(op,seed) for op in opponents for seed in seeds}
    assert all(set(g)=={"reserve","caro","fianchetto"} for g in groups.values())
    reports={}
    eligible=[]
    for arm in ("caro","fianchetto"):
        by_seed=Counter()
        clean=Counter()
        totals=Counter()
        by_op={}
        for op in opponents:
            cell=Counter()
            for seed in seeds:
                group=groups[op,seed]
                a,c = group[arm],group["reserve"]
                gain=a["points"]-c["points"]
                cell.update(games=1, candidate=a["points"], native=c["points"], gain=gain,
                            candidateForfeits=int(a["failedSide"]=="black"),
                            opponentForfeits=int(a["failedSide"]=="white"),
                            controlForfeits=int(c["failedSide"]=="black"),
                            controlOpponentForfeits=int(c["failedSide"]=="white"))
                by_seed[seed]+=gain
                if not a["failedSide"] and not c["failedSide"]:
                    clean.update(pairs=1,candidate=a["points"],native=c["points"],gain=gain)
            assert selection["scores"][op][arm]["points"]==cell["candidate"]
            assert selection["scores"][op]["reserve"]["points"]==cell["native"]
            by_op[op]=cell
            totals.update(cell)
        split=[sum(v for k,v in by_seed.items() if k%2==n) for n in (0,1)]
        worst=min(c["gain"] for c in by_op.values())
        passed=(totals["gain"]>=4 and min(split)>0 and worst>=-2 and
                sum(c["gain"]>=0 for c in by_op.values())>=2 and totals["candidateForfeits"]==0)
        if passed:
            eligible.append((totals["gain"],worst,arm))
        reports[arm]=dict(byOpponent=by_op,total=totals,seedHalfGains=split,
                          cleanPairsSensitivity=clean,pairedSeedInterval=interval(by_seed,3),passes=passed)
    winner=max(eligible)[2] if eligible else None
    assert selection["selected"]==winner
    out=LOCAL/"selection-review.json"
    result=dict(selected=winner,comparisons=reports,trajectories=trajectories(rows),sourceCheck=pins,audit=sha(audit_path),protocol=sha(STUDY/"protocol.json"),
                remoteDecision=sha(STUDY/"selection.json"),implementation=sha(Path(__file__)))
    if out.exists():
        prior=read(out)
        assert prior["comparisons"]==json.loads(json.dumps(reports)) and prior["selected"]==winner
    else:
        save(out,result)
    print(json.dumps({"selected":winner,"comparisons":reports}))


if __name__=="__main__":
    with compute_slot("Close the opening training comparison"):
        main()
