"""Can even perfect reply information help a two-ply private value choose between moves?"""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice import tactical_menu_study as study,followup_rollout as rollout,tactical_menus as tactics
from benchmarks.submission_composition.study import read,save,sha


def distribution(fens,actions,ply):
    values=[defaultdict(lambda:[0.,0.]) for a in actions]
    learned={}
    policies={}
    side=ply%2==0
    for fen,n in Counter(fens).items():
        node=rollout.Position(FowBoard(fen),side)
        assert node.board.turn==side
        for ia,name in enumerate(actions):
            weight=n/len(fens)
            pos=node if node.points is not None else node.after(chess.Move.from_uci(name))
            if pos.points is not None:
                bucket=values[ia]["end"];bucket[0]+=weight;bucket[1]+=weight*pos.points
                continue
            menu,p,_=pos.distribution(rollout.PLAYER,ply+1,policies)
            key=pos.before,pos.view(not side),tuple(menu)
            if key not in learned:
                x=tactics.action_features(key[1],key[0],not side,menu)
                logits=x@study.COEF+np.log(p)
                w=np.exp(logits-logits.max())
                learned[key]=.5*(p+w/w.sum())
            for m,prob in zip(menu,learned[key],strict=True):
                mass=prob*weight
                leaf=pos.after(m).leaf(rollout.PLAYER,ply+2)
                bucket=values[ia][m.uci()];bucket[0]+=mass;bucket[1]+=mass*leaf
    assert all(abs(sum(v[0] for v in dist.values())-1)<1e-7 for dist in values)
    return [dict(dist) for dist in values]


def baseline(tables):
    return [sum(joint for prob,joint in d.values()) for d in tables]


def conditioned(tables, pair, fallback):
    if not all(k in d for k,d in zip(pair,tables,strict=True)):
        return fallback,False
    return [d[k][1]/d[k][0] for k,d in zip(pair,tables,strict=True)],True


def one(args):
    tag,c,trace,fen,responses=args
    row=next(r for r in map(json.loads,(ROOT/trace).read_text().splitlines()) if r["ply"]==c["ply"])
    assert row["move"]==c["actions"][0] and row["roots"]
    sampled=distribution(row["roots"],c["actions"],c["ply"])
    actual=distribution([fen],c["actions"],c["ply"])
    sob,truth=baseline(sampled),baseline(actual)
    rows=[]
    for (op,t),replies in sorted(responses.items()):
        p,ok=conditioned(sampled,replies,sob)
        q,ok2=conditioned(actual,replies,truth)
        alt=responses[op,1-t]
        r,ok3=conditioned(sampled,alt,sob)
        u,ok4=conditioned(actual,alt,truth)
        rows.append(dict(group=tag,index=c["index"],seed=c["originSeed"],op=op,repeat=t,actions=c["actions"],
                         replies=replies,allRoots=sob,knowBoard=truth,knowReply=p,knowBoth=q,otherReply=r,
                         otherBoth=u,support=[ok,ok2,ok3,ok4]))
    return rows


def main():
    design=Path(__file__).with_name("reply_value_oracle_design.json");p=read(design)
    folder=ROOT/"results"/p["id"];folder.mkdir(exist_ok=False)
    jobs=[]
    result_files={}
    pins={}
    coeff=ROOT/"results"/study.ID/"model.json"
    for path in (design,Path(__file__),coeff,ROOT/study.MODEL):pins[str(path.relative_to(ROOT))]=sha(path)
    for tag in p["sources"]:
        path=ROOT/f"benchmarks/plans/{tag}.json";plan=read(path);archive=ROOT/plan["output"]
        historical=(ROOT/"results/local-exchange-choice-failure-review-2026-11-18-v1/review.json" if "exchange-choice" in tag else archive/"challenger-review.json")
        pins[str(historical.relative_to(ROOT))]=sha(historical)
        pins[str(path.relative_to(ROOT))]=sha(path)
        for i,c in plan["cases"].items():
            replies=defaultdict(lambda:[None,None])
            for j in plan["jobs"]:
                if str(j["parent"])!=i:continue
                sub=archive/f"branch-{j['index']:04d}"
                source=sub/"moves.jsonl"
                pins[str(source.relative_to(ROOT))]=sha(source)
                with source.open() as f:
                    first=json.loads(next(f))["move"]
                    nxt=next(f,None)
                assert first==c["actions"][j["action"]]
                replies[j["opponent"],j["repeat"]][j["action"]]=json.loads(nxt)["move"] if nxt else "end"
                result_files[tag,int(i),j["opponent"],j["repeat"],j["action"]]=sub/"result.json"
            assert len(replies)==4 and all(None not in v for v in replies.values())
            actor="opponent" if "exchange-choice" in tag else "candidate"
            trace=c["sourceFolder"]+"/"+actor+".jsonl"
            assert sha(ROOT/trace)==plan["remoteHashes"][trace]
            pins[trace]=sha(ROOT/trace)
            board=FowBoard()
            prefix=ROOT/plan["discovery"]/c["id"]/"prefix.json"
            pins[str(prefix.relative_to(ROOT))]=sha(prefix)
            for m in read(prefix):board.push_uci(m["move"])
            assert board.ply()==c["ply"]
            jobs.append((tag,c,trace,board.fen(en_passant="fen"),dict(replies)))
    with ProcessPoolExecutor(6,initializer=study.init_fit,initargs=(study.MODEL,read(coeff)["coefficients"])) as pool:
        rows=[r for group in pool.map(one,jobs) for r in group]
    save(folder/"forecasts.json",rows)
    arms=("native","allRoots","knowBoard","knowReply","knowBoth","otherReply","otherBoth")
    groups=defaultdict(Counter)
    gains=defaultdict(lambda:defaultdict(list))
    margins=defaultdict(list)
    case_scores=[]
    upper=0
    switches=Counter()
    for row in read(folder/"forecasts.json"):
        side=next(c["side"] for tag,c,*_ in jobs if tag==row["group"] and c["index"]==row["index"])
        points=[]
        for arm in (0,1):
            f=result_files[row["group"],row["index"],row["op"],row["repeat"],arm]
            pins[str(f.relative_to(ROOT))]=sha(f)
            res=read(f);assert res["job"]["action"]==arm
            points.append({"1-0":float(side=="white"),"0-1":float(side=="black"),"1/2-1/2":.5}[res["result"]])
        upper+=max(points)
        decisions={"native":0,**{a:int(row[a][1]-row[a][0]>.03) for a in arms[1:]}}
        for a,ch in decisions.items():
            groups[row["group"]+"/"+row["op"]][a]+=points[ch]
            gains[a][row["seed"]].append(points[ch]-points[decisions["allRoots"]])
            switches[a]+=int(ch!=decisions["allRoots"])
            if a!="native":margins[a].append([row[a][1]-row[a][0],points[1]-points[0]])
        case_scores.append(dict(seed=row["seed"],opponent=row["op"],points=points,decisions=decisions))
    stats={}
    for a,by_seed in gains.items():
        assert all(len(v)==4 for v in by_seed.values())
        v=np.array([np.mean(vs) for vs in by_seed.values()])
        boot=np.random.default_rng(p["seed"]).choice(v,(20000,len(v))).mean(1)
        stats[a]=dict(gain=float(v.mean()),interval=np.quantile(boot,[.025,.975]).tolist(),
                      switches=switches[a],correlation=float(np.corrcoef(np.array(margins[a]).T)[0,1]) if a!="native" else None)
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    save(folder/"pins.json",pins)
    result=dict(groups=groups,stats=stats,games=len(result_files),pairs=len(rows),families=len(gains["native"]),oraclePerPairUpper=upper,
                supports=np.sum([r["support"] for r in rows],axis=0).tolist(),cases=case_scores,forecasts=sha(folder/"forecasts.json"),
                pins=sha(folder/"pins.json"))
    save(folder/"review.json",result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("cases","pins","forecasts")}))


if __name__=="__main__":
    with compute_slot("postgame paired counterfactual reply-value diagnostic"):main()
