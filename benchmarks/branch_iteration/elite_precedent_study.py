"""Freeze a private-history expert library, test its actions, and score terminal interventions."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import math
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.worker_v3 import restore_referee
from benchmarks.correction_returns.branch import position
from benchmarks.opponent_portfolio.review_fidelity import reference
from benchmarks.public_policy.private_stream import Stream
from benchmarks.public_prior.inference import Prior
from benchmarks.submission_composition.study import read, save, sha
from research.elite_precedents import Library, normalize_move, representation
from referee import fow_moves

def digest(*parts):
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()

def family(moves):
    return digest(*moves[:12])

def opening(game):
    return family([f["move"] for f in game["frames"][1:13]])

def reserve_inputs(plan, metadata, teams):
    branch_families = set()
    for name in ("historical", "fresh"):
        parent = read(ROOT / plan[name])
        for case in parent["cases"].values():
            prefix = read(ROOT / parent["discovery"] / case["id"] / "prefix.json")
            assert len(prefix) >= 12
            branch_families.add(family([f["move"] for f in prefix]))
    old = read(ROOT / plan["oldInventory"])
    old_ids = set()
    old_families = set()
    for row in old["games"]:
        if row["teachers"]:
            old_ids.add(row["id"])
            if row["plies"] >= 12:
                old_families.add(opening(read(ROOT / row["path"])))
    used = set(branch_families)
    selected = []
    short = []
    for tid in sorted(teams, key=lambda k:teams[k]["rank"]):
        if teams[tid]["rank"] > 5:
            continue
        for side in ("white", "black"):
            for when in (12, 24, 48):
                ply = when + int(side == "black")
                candidates = [g for g in metadata if g[side+"PlayerId"] == tid and g["plies"] > ply
                              and g["id"] not in old_ids and g["family"] not in old_families]
                candidates.sort(key=lambda g:digest(plan["seed"], tid, side, ply, g["id"]))
                count = 0
                for g in candidates:
                    if g["family"] in used:
                        continue
                    selected.append(dict(game=g["id"], path=g["path"], family=g["family"], side=side,
                                         team=teams[tid]["name"], rank=teams[tid]["rank"], ply=ply))
                    used.add(g["family"])
                    count += 1
                    if count == 2:
                        break
                if count != 2:
                    short.append(dict(team=tid, side=side, ply=ply, missing=2-count))
    return selected, used, short

def library(plan, metadata, teams, excluded, folder):
    rows = []
    for g in metadata:
        if g["family"] in excluded:
            continue
        frames = read(ROOT / g["path"])["frames"]
        for seat, side in enumerate(("white", "black")):
            if teams[g[side+"PlayerId"]]["rank"] > 5:
                continue
            phase = 2 * (int(digest(plan["seed"], g["id"], side), 16) % 4) + seat
            stream = Stream(side)
            for ply, frame in enumerate(frames[:-1][:96]):
                features = stream.observe(frame[side], frame["clocks"][seat])
                if features is None:
                    continue
                move = frames[ply+1]["move"]
                stream.record(move)
                if ply >= 12 and ply % 8 == phase:
                    encoded = representation(features["view"], features["memory"], features["ages"], side)
                    rows.append((digest(plan["seed"],g["id"],side,ply), encoded, ply,
                                 normalize_move(move,side),g["family"],g["id"]))
    rows.sort(key=lambda r:r[0])
    groups = sorted({r[4] for r in rows})
    index = {g:i for i,g in enumerate(groups)}
    data = Library(np.stack([r[1] for r in rows]),np.array([r[2] for r in rows],dtype=np.uint8),
                   np.array([r[3] for r in rows]),np.array([index[r[4]] for r in rows],dtype=np.int32))
    assert not set(groups) & excluded
    np.savez_compressed(folder / "library.npz", boards=data.boards, plies=data.plies,
                        moves=data.moves, families=data.families)
    return data, dict(rows=len(rows),games=len({r[5] for r in rows}),families=len(groups),
                      sha256=sha(folder/"library.npz"))

def feature(history):
    side = history["side"]
    stream = Stream(side)
    for t, obs in enumerate(history["observations"]):
        f = stream.observe(obs, history["clock"])
        if f is not None and t < len(history["observations"]) - 1:
            stream.record(history["ownMoves"][str(t)])
    assert f is not None
    return f

def archive(plan, spec, folder):
    game = read(ROOT / spec["path"])
    ply = spec["ply"]
    frames = game["frames"]
    board, _, clocks = restore_referee(game,ply)
    def cost(t):
        who = t % 2
        return frames[t]["clocks"][who] + 2. - frames[t+1]["clocks"][who]
    prefix = [dict(move=frames[t+1]["move"],elapsed=cost(t)) for t in range(ply)]
    d = folder / "origins" / spec["game"]
    save(d/"prefix.json",prefix)
    for seat,side in enumerate(("white","black")):
        save(d/(side+"-private.json"),dict(side=side,clock=clocks[seat],observations=[f[side] for f in frames[:ply+1]],
                                           ownMoves={str(t):prefix[t]["move"] for t in range(seat,ply,2)}))
    case = dict(id=spec["game"], side=spec["side"], ply=ply)
    other, _, _, histories = position(dict(discovery=str(d.parent.relative_to(ROOT))),case)
    assert other.fen()==board.fen()
    assert 0 <= cost(ply) < clocks[ply%2]
    f = feature(histories[spec["side"]])
    assert sorted(f["legal"]) == sorted(m.uci() for m in fow_moves(board))
    return f, cost(ply)

def rank(row, actual):
    order = sorted(row, key=lambda m:(-row[m],m))
    return dict(first=order[0], top1=actual==order[0], top3=actual in order[:3],
                loss=-math.log(row[actual]), rank=order.index(actual)+1)

def frozen_selection(plan, data, parent_path):
    p=read(ROOT / parent_path)
    rows=[]
    for spec in p["cases"].values():
        side=spec["side"]
        h=read(ROOT/p["discovery"]/spec["id"]/(side+"-private.json"))
        votes=data.votes(feature(h),plan["neighbors"])
        orig,alt=spec["policy"]["native"],spec["policy"]["diverse"]
        choices={}
        for arm, counts in votes.items():
            choices[arm]=alt if counts[alt]>=3 and counts[alt]>counts[orig] else orig
        rows.append(dict(id=spec["id"],native=orig,four=alt,selector=choices,
                         votes={arm:{a:c[a] for a in sorted({orig,alt})} for arm,c in votes.items()}))
    return rows

def freeze(plan,path):
    folder=ROOT/plan["output"]
    folder.mkdir(exist_ok=False)
    save(folder/"protocol.json",plan)
    p=ROOT/plan["collection"]
    manifest=read(p/"manifest.json")
    catalog=read(p/"plan.json")
    assert manifest["bothTop20"] and manifest["activeVersionsOnly"] and manifest["publicOnly"]
    assert manifest["planSha256"]==sha(p/"plan.json") and catalog["leaderboardSha256"]==sha(p/"leaderboard.json")
    teams={t["id"]:t for t in catalog["teams"]}
    metadata=[]
    for g in manifest["games"]:
        assert all(teams[g[s+"PlayerId"]]["rank"]<=20 and teams[g[s+"PlayerId"]]["activeVersion"]==g[s+"Version"] for s in ("white","black"))
        if all(teams[g[s+"PlayerId"]]["rank"]>5 for s in ("white","black")) or g["plies"]<=12:
            continue
        assert sha(ROOT/g["path"])==g["sha256"]
        game=read(ROOT/g["path"])
        assert game["id"]==g["id"] and all(game[k]==g[k] for k in ("whitePlayerId","blackPlayerId","whiteVersion","blackVersion"))
        assert len(game["frames"])-1==g["plies"] and game["timeControl"]==dict(baseSeconds=180.,incrementSeconds=2.)
        metadata.append(dict(**g,family=opening(game)))
    selected,excluded,short=reserve_inputs(plan,metadata,teams)
    save(folder/"selection.json",dict(positions=selected,unfilledStrata=short,excludedFamilies=sorted(excluded)))
    data,info=library(plan,metadata,teams,excluded,folder)
    choices={n:frozen_selection(plan,data,plan[n]) for n in ("fresh","historical")}
    save(folder/"choices.json",choices)
    pins=[path,Path(__file__),ROOT/"research/elite_precedents.py",p/"manifest.json",p/"plan.json",p/"leaderboard.json",
          ROOT/plan["prior"],ROOT/plan["oldInventory"],ROOT/plan["fresh"],ROOT/plan["historical"],
          ROOT/"benchmarks/public_policy/private_stream.py",ROOT/"benchmarks/public_policy/learning_data.py",
          ROOT/"benchmarks/opponent_portfolio/review_fidelity.py",ROOT/"benchmarks/correction_returns/branch.py",
          ROOT/"benchmarks/continuation_value/worker_v3.py"]
    save(folder/"freeze.json",dict(library=info,choiceSha256=sha(folder/"choices.json"),
        selectionSha256=sha(folder/"selection.json"),pins={str(p.relative_to(ROOT)):sha(p) for p in pins}))
    weights={k:v.astype(np.float64) for k,v in Prior(ROOT/plan["prior"]).weights.items()}
    public=[]
    for spec in selected:
        f,seconds=archive(plan,spec,folder)
        counts=data.votes(f,plan["neighbors"])
        probs={n:{a:(v+1/len(c))/(sum(c.values())+1) for a,v in c.items()} for n,c in counts.items()}
        probs["prior"]=dict(zip(f["legal"],map(float,reference(f,weights)),strict=True))
        assert all(abs(sum(c.values())-1)<1e-6 for c in probs.values())
        observed=read(ROOT/spec["path"])["frames"][spec["ply"]+1]["move"]
        public.append(dict(**spec,actual=observed,rootSeconds=seconds,legal=len(f["legal"]),
                           models={n:rank(c,observed) for n,c in probs.items()}))
    save(folder/"public-decisions.json",public)
    rng=random.Random(plan["seed"])
    groups=defaultdict(list)
    for g in public:
        groups[g["rank"]].append(g["models"]["phase"]["loss"]-g["models"]["retrieval"]["loss"])
    samples=sorted(sum(sum(rng.choices(ls,k=len(ls))) for ls in groups.values())/len(public) for _ in range(10000))
    result=dict(training=info,heldout=len(public),shortages=short,models={
        n:{k:sum(t["models"][n][k] for t in public)/(len(public) if k=="loss" else 1)
           for k in ("loss","top1","top3")} for n in ("retrieval","phase","prior")},
        gainVsPhase=float(np.mean([v for ls in groups.values() for v in ls])),
        paired95=[samples[249],samples[9749]],predictionPassed=samples[249]>0,
        switches={cohort:{arm:sum(r["selector"][arm]!=r["native"] for r in rows)
                          for arm in ("retrieval","phase")} for cohort,rows in choices.items()})
    save(folder/"public-review.json",result)
    print(json.dumps(result),flush=True)

def terminal(plan,panel):
    folder=ROOT/plan["output"]
    assert sha(folder/"choices.json")==read(folder/"freeze.json")["choiceSha256"]
    p=read(ROOT/plan[panel]);out=ROOT/p["output"]
    assert read(out/"wire-review.json")["privateBranches"]==len(p["jobs"])
    choices={r["id"]:r for r in read(folder/"choices.json")[panel]}
    totals=defaultdict(Counter); groups=defaultdict(lambda:defaultdict(list))
    for c in p["cases"].values():
        r=choices[c["id"]]
        assert (r["native"],r["four"])==(c["policy"]["native"],c["policy"]["diverse"])
        for defender in p["opponents"]:
            for rep in range(p["repeats"]):
                returns={}
                for j in p["jobs"]:
                    if (j["parent"],j["opponent"],j["repeat"])!=(c["index"],defender,rep):
                        continue
                    end=read(out/f"branch-{j['index']:04d}"/"result.json")
                    assert end["status"]=="complete" and end["job"]==j
                    returns[c["actions"][j["action"]]]=.5 if end["result"]=="1/2-1/2" else float((end["result"]=="1-0")==(c["side"]=="white"))
                points={a:returns[m] for a,m in dict(native=r["native"],four=r["four"],**r["selector"]).items()}
                totals[defender].update(points)
                groups[defender][c["originSeed"]].append(points["retrieval"]-points["native"])
    result={}
    for defender,families in groups.items():
        rng=random.Random(plan["seed"])
        means=[]
        for _ in range(10000):
            draw=rng.choices(list(families.values()),k=len(families))
            means.append(sum(map(sum,draw))/sum(map(len,draw)))
        means.sort()
        result[defender]=dict(points=dict(totals[defender]),denominator=len(choices)*p["repeats"],
                              paired95=[means[249],means[9749]])
    evidence=read(folder/"public-review.json")
    passed=(panel=="fresh" and evidence["predictionPassed"] and evidence["switches"][panel]["retrieval"]>=4 and
            all(r["paired95"][0]>0 and r["points"]["retrieval"]>=r["points"]["phase"] for r in result.values()))
    doc=dict(scores=result,qualifies=passed)
    save(folder/(panel+"-terminal.json"),doc)
    print(json.dumps(doc))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    with compute_slot(plan["id"]):
        if sys.argv[2]=="freeze":
            freeze(plan,path)
        elif sys.argv[2] in ("historical","fresh"):
            terminal(plan,sys.argv[2])
        else:
            raise ValueError("Expected freeze, historical, or fresh")
