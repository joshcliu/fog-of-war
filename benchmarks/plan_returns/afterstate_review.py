"""Compare frozen private afterstate proposals on previously played terminal branches."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard,observation
from benchmarks.branch_iteration.native_planner_agreement import paired_interval
from benchmarks.branch_iteration.public_dynamics_corpus import opening
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.afterstate_geometry import GeometryModel,certain_loss,projections,relations
from research.private_action_returns import History

PROTOCOL=ROOT/"benchmarks/plans/afterstate-archived-decisions-2026-11-16-v1.json"
ARMS=("after-joint","before-joint","after-imitation")


def rankings(history,models,legal):
    context,squares,before,after=projections(history,legal)
    post=relations(history,squares,after)
    pre=relations(history,squares,before)
    scores={}
    for arm,model in models.items():
        heads=model.heads(context,post if model.projected else pre)
        scores[arm]=model.rank(heads)
    return scores,certain_loss(post)


def select(plan,case,models):
    folder=ROOT/plan["discovery"]/case["id"]
    data=read(folder/(case["side"]+"-private.json"))
    white=case["side"]=="white"
    h=History(white)
    for ply,view in enumerate(data["observations"]):
        h.observe(view)
        if str(ply) in data["ownMoves"]:
            assert (ply%2==0)==white
            h.tracker.record_move(chess.Move.from_uci(data["ownMoves"][str(ply)]))
    assert h.ply==case["ply"]
    legal=sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
    menu=[m.uci() for m in legal]
    ranks,certain=rankings(h,models,legal)
    native=case["policy"]["native"]
    candidates=[native,*[a for a in case["actions"] if a!=native]]
    available=[a for a in candidates if not certain[menu.index(a)]] or candidates
    return dict(id=case["id"],index=case["index"],sourceFamily=case["originSeed"],privateHash=sha(folder/(case["side"]+"-private.json")),
                available=available,native=native,**{s:max(available,key=lambda a:float(scores[menu.index(a)]))
                                                      for s,scores in ranks.items()})


def historical(plan,root,choices):
    assert read(root/"wire-review.json")["cleanExits"]==2*len(plan["jobs"])
    points={}
    for j in plan["jobs"]:
        case=plan["cases"][str(j["parent"])]
        r=read(root/f"branch-{j['index']:04d}"/"result.json")
        assert r["job"]==j and r["status"]=="complete"
        outcome=r["result"]
        assert outcome in ("1-0","0-1","1/2-1/2")
        k=(j["parent"],j["opponent"],j["repeat"],case["actions"][j["action"]])
        assert k not in points
        points[k]=.5 if outcome=="1/2-1/2" else float((outcome=="1-0")== (case["side"]=="white"))
    summary={}
    rows=[]
    for opp in plan["opponents"]:
        delta=defaultdict(list);totals=Counter()
        for row in choices:
            scores={arm:sum(points[row["index"],opp,r,row[arm]] for r in range(plan["repeats"]))
                    for arm in ("native",*ARMS)}
            totals.update(scores)
            for arm in ARMS:
                delta[arm].append((row["sourceFamily"],(scores[arm]-scores["native"])/plan["repeats"]))
            rows.append(dict(id=row["id"],opponent=opp,points=scores))
        assert choices
        summary[opp]=dict(points=totals,denominator=len(choices)*plan["repeats"],paired95={a:paired_interval(d) for a,d in delta.items()})
    return summary,rows


def test_positions(parent_dir,seed,families,models):
    draws={}
    for arm in ARMS[:2]:
        path=parent_dir/f"{seed}-{arm}"/"test.jsonl"
        draws[arm]={(r["game"],r["ply"]):r for line in path.open() if (r:=json.loads(line))}
    pairs=Counter();hidden=Counter();examples={}
    for case in families["test"]:
        g=read(ROOT/case["path"])
        board=FowBoard()
        seats={s:History(s) for s in (True,False)}
        for ply,(frame,after) in enumerate(zip(g["frames"],g["frames"][1:])):
            key=case["id"],ply
            for s,h in seats.items():
                h.observe(frame["white" if s else "black"])
            side=board.turn;h=seats[side]
            if key in draws[ARMS[0]]:
                a,b=(draws[arm][key] for arm in ARMS[:2])
                pairs["sameChoice" if a["first"]==b["first"] else "changed"]+=1
                tag=("bothUnsafe" if b["chosenExposesKing"] else "introduced") if a["chosenExposesKing"] else (
                     "saved" if b["chosenExposesKing"] else "bothSafe")
                pairs[tag]+=1
                if tag!="bothSafe":
                    legal=sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
                    ranks,_=rankings(h,models,legal)
                    branch={}
                    for arm,entry in zip(ARMS,(a,b)):
                        idx=entry["first"]
                        assert idx==int(np.argmax(ranks[arm]))
                        m=legal[idx]
                        board.push(m)
                        attackers=list(board.attackers(not side,board.king(side)))
                        assert bool(attackers)==entry["chosenExposesKing"]
                        unseen=bool(attackers) and all(h.tracker.current[s]=="?" for s in attackers)
                        if unseen: hidden[arm]+=1
                        branch[arm]=dict(move=m.uci(),exposure=bool(attackers),attackers=[chess.square_name(s) for s in attackers],
                                         allHidden=unseen)
                        board.pop()
                    if tag not in examples:
                        examples[tag]=dict(game=case["id"],ply=ply,white=side,view=h.tracker.current,
                                           played=after["move"],gameResult=g["result"],alternatives=branch)
            m=chess.Move.from_uci(after["move"]);h.tracker.record_move(m);board.push(m)
    assert pairs["changed"]+pairs["sameChoice"]==len(draws[ARMS[0]])
    return dict(positions=pairs,allSelectedAttackersHidden=hidden,examples=examples)


def main():
    p=read(PROTOCOL);base=read(ROOT/p["parent"]);trained=ROOT/base["output"]
    review=read(trained/"offline-review.json")
    families=read(trained/"families.json")
    training={g["family"] for g in families["train"]}
    models={}
    for arm in ARMS:
        path=trained/f"{p['seed']}-{arm}"/"player.npz"
        assert sha(path)==review["panels"][f"{p['seed']}-{arm}"]["weights"]
        models[arm]=GeometryModel(path)
    out=ROOT/p["output"];out.mkdir(exist_ok=False)
    plans={};choices={};excluded={}
    for cohort in p["cohorts"]:
        plan=read(ROOT/"benchmarks/plans"/(cohort+".json"));plans[cohort]=plan
        choices[cohort]=[];excluded[cohort]=[]
        for case in plan["cases"].values():
            prefix=read(ROOT/plan["discovery"]/case["id"]/"prefix.json")
            if opening([v["move"] for v in prefix]) in training:
                excluded[cohort].append(case["id"])
            else:
                choices[cohort].append(select(plan,case,models))
    save(out/"sealed.json",dict(choices=choices,trainingOverlaps=excluded))
    panels={}
    for cohort,plan in plans.items():
        panels[cohort],rows=historical(plan,ROOT/plan["output"],choices[cohort])
        save(out/(cohort+"-points.json"),rows)
    audit=test_positions(trained,p["seed"],families,models)
    save(out/"review.json",dict(choices=sha(out/"sealed.json"),panels=panels,heldoutPositions=audit,
                                protocol=sha(PROTOCOL),fit=sha(trained/"offline-review.json"),runner=sha(Path(__file__))))
    print(json.dumps({k:{opp:dict(v["points"]) for opp,v in panel.items()} for k,panel in panels.items()}))
    print(json.dumps(audit))


if __name__=="__main__":
    with compute_slot("archived private afterstate decisions and king captures"):
        main()
