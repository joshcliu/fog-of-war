"""Can a learned attack map identify better complete worlds for ordinary search?"""
from collections import Counter
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.branch_iteration.elite_precedent_study import feature
from benchmarks.branch_iteration.population_return_review import bounds
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha
from research.private_attack_map import AttackMap,project
from research.attack_map_worlds import match
from reference.evaluator import Stockfish

def masks(board,moves):
    flip=0 if board.turn else 56
    children=[]
    fields=[]
    for move in moves:
        child=board.copy(stack=False)
        child.push(move)
        children.append(child)
        fields.extend(int(child.is_attacked_by(child.turn,sq^flip)) for sq in range(64))
    return children,fields

def decide(r,h,model,sf):
    moves=(r["native"],r["four"])
    arms=("uniform","geometry","memory","override")
    row={k:r[k] for k in ("id","cohort","native","four","group")}
    if moves[0]==moves[1] or len(r.get("fens",[]))<4:
        return dict(row,actions=dict.fromkeys(arms,moves[0]),evaluated=False)
    f=feature(h)
    target=[]
    for m in moves:
        post=project(f,m)
        target.extend(model.probabilities(post,sq)[0][:2] for sq in range(64))
    model_targets=np.array(target).T
    features=[];values=[]
    for fen in r["fens"]:
        board=FowBoard(fen)
        assert f["view"]==observation(board,board.turn) and f["legal"]==sorted(m.uci() for m in fow_moves(board))
        parsed=[board.parse_uci(m) for m in moves]
        children,flags=masks(board,parsed)
        features.append(flags)
        values.append([(v if board.turn else -v) for v in sf.children(board,parsed,children)])
    a=np.asarray(features,dtype=np.float64)
    v=np.asarray(values)
    weights={"uniform":np.full(len(a),1./len(a))}
    gaps={}
    for arm,target_vector in zip(("geometry","memory"),model_targets,strict=True):
        weights[arm],gaps[arm]=match(a,target_vector)
    scores={arm:(w@v).tolist() for arm,w in weights.items()}
    actions={arm:moves[int(s[1]>s[0]+1e-12)] for arm,s in scores.items()}
    actions["override"]=actions["memory"] if actions["uniform"]==moves[0] else moves[0]
    return dict(row,evaluated=True,actions=actions,values=scores,gaps=gaps,
                effective={k:1/float(w@w) for k,w in weights.items()},
                masks={k:(w@a).tolist() for k,w in weights.items()})

def freeze(p,path):
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    plans={name:read(ROOT/p[name]) for name in ("historical","fresh")}
    library=AttackMap.load(ROOT/p["map"]);sf=Stockfish(ROOT/p["engine"])
    files=[path,Path(__file__),ROOT/"research/private_attack_map.py",ROOT/"research/attack_map_worlds.py",
           ROOT/p["boards"],ROOT/p["map"],ROOT/p["engine"],ROOT/p["historical"],ROOT/p["fresh"],ROOT/"reference/evaluator.py"]
    rows=[]
    try:
        for r in read(ROOT/p["boards"]):
            parent=plans[r["cohort"]]
            case=next(c for c in parent["cases"].values() if c["id"]==r["id"])
            source=ROOT/parent["discovery"]/r["id"]/(case["side"]+"-private.json")
            files.append(source)
            rows.append(decide(r,read(source),library,sf))
    finally:
        sf.close()
    save(out/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in files})
    save(out/"choices.json",rows)
    report={}
    for name in plans:
        panel=[r for r in rows if r["cohort"]==name]
        report[name]={a:sum(r["actions"][a]!=r["native"] for r in panel) for a in panel[0]["actions"]}
    save(out/"freeze.json",dict(sha256=sha(out/"choices.json"),changes=report))
    print(json.dumps(report))

def review(p,panel,terminal):
    out=ROOT/p["output"];parent=read(ROOT/p[panel]);source=ROOT/parent["output"]
    assert sha(out/"choices.json")==read(out/"freeze.json")["sha256"]
    cases={c["id"]:c for c in parent["cases"].values()}
    rows=[r for r in read(out/"choices.json") if r["cohort"]==panel]
    if not terminal:
        losses={a:[] for a in ("uniform","geometry","memory")}
        effective=[]
        for r in rows:
            if not r["evaluated"]:continue
            board,_,_,_=position(parent,cases[r["id"]])
            _,bits=masks(board,[board.parse_uci(m) for m in (r["native"],r["four"])])
            for arm in losses:losses[arm].append((r["group"],float(np.mean((np.array(r["masks"][arm])-bits)**2))))
            effective.append(r["effective"]["memory"])
        gains=[(a[0],a[1]-b[1]) for a,b in zip(losses["uniform"],losses["memory"],strict=True)]
        result=dict(brier={a:float(np.mean([v for _,v in scores])) for a,scores in losses.items()},
                    gain=bounds(gains),effectiveWorldsMedian=float(np.median(effective)))
        save(out/(panel+"-physical.json"),result);print(json.dumps(result));return
    assert read(source/"wire-review.json")["privateBranches"]==len(parent["jobs"])
    pts={}
    for j in parent["jobs"]:
        c=parent["cases"][str(j["parent"])]
        end=read(source/f"branch-{j['index']:04d}"/"result.json")
        assert end["status"]=="complete" and end["job"]==j
        y=.5 if end["result"]=="1/2-1/2" else float((end["result"]=="1-0")==(c["side"]=="white"))
        key=(c["id"],c["actions"][j["action"]],j["opponent"],j["repeat"])
        assert key not in pts
        pts[key]=y
    report={}
    for defender in parent["opponents"]:
        total=Counter();gains=[]
        for r in rows:
            values={a:sum(pts[r["id"],m,defender,j] for j in range(parent["repeats"]))
                    for a,m in dict(native=r["native"],**r["actions"]).items()}
            total.update(values)
            gains.append((r["group"],(values["override"]-values["native"])/parent["repeats"]))
        report[defender]=dict(points=total,denominator=len(rows)*parent["repeats"],difference=bounds(gains))
    qualifies=(panel=="fresh" and read(out/(panel+"-physical.json"))["gain"]["paired95"][0]>0
               and read(out/"freeze.json")["changes"][panel]["override"]>=4
               and all(v["difference"]["paired95"][0]>0 for v in report.values()))
    save(out/(panel+"-terminal.json"),dict(scores=report,qualified=qualifies));print(json.dumps(report))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();p=read(path)
    with compute_slot(p["id"]):
        if sys.argv[2]=="freeze":freeze(p,path)
        else:
            panel,stage=sys.argv[2:]
            assert panel in ("historical","fresh") and stage in ("physical","terminal")
            review(p,panel,stage=="terminal")
