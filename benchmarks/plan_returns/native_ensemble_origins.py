"""Select fresh native disagreements from private records; reconstruct both stems after sealing."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.plan_returns.native_ensemble_replication import first_reply,select
from benchmarks.plan_returns.on_policy_distillation import opening_hash
from benchmarks.submission_composition.study import read,save,sha
from referee import observation

DESIGN=ROOT/"benchmarks/plans/native-ensemble-forced-origins-2026-11-16-v1.json"


def stem(study,case):
    path=ROOT/study["discovery"]/case["id"]/"prefix.json"
    return opening_hash([r["move"] for r in read(path)])


def first_two(folder):
    with (folder/"moves.jsonl").open() as stream:
        return [json.loads(next(stream)) for _ in range(2)]


def main():
    design=read(DESIGN)
    assert read(ROOT/design["qualification"])["passed"]
    base=read(ROOT/"results"/design["reserve"]/"protocol.json")
    excluded={stem(base,c) for c in base["cases"].values()}
    seeds={c["originSeed"] for c in base["cases"].values()}
    with compute_slot("seal new native ensemble disagreements without game outcomes"):
        out=ROOT/"results"/design["id"]
        out.mkdir(exist_ok=False)
        candidates=[]
        counts=Counter()
        for name in design["sources"]:
            folder=ROOT/"results"/name
            spec=read(folder/"protocol.json")
            jobs=defaultdict(dict)
            for j in spec["jobs"]:
                if j["opponent"]=="release" and j["repeat"]<2:
                    jobs[j["parent"],j["action"]][j["repeat"]]=j
            for (parent,action),pair in jobs.items():
                c=spec["cases"][str(parent)]
                opening=stem(spec,c)
                if opening in excluded or c["originSeed"] in seeds or len(pair)!=2:
                    continue
                rows=[];side="white" if c["side"]=="black" else "black"
                for i in (0,1):
                    branch=folder/f"branch-{pair[i]['index']:04d}"
                    cmd=read(branch/side/"command.json")
                    assert cmd[4].endswith("/benchmarks/continuation_value/actor_v3.py") and cmd[6].endswith("/"+base["payload"])
                    rows.append(first_reply(folder,c,pair[i]))
                if rows[0] is None or rows[1] is None:
                    assert rows==[None,None]
                    continue
                a,b=rows
                assert (a["view"],a["clock"],a["legal"])==(b["view"],b["clock"],b["legal"]) and a["seed"]!=b["seed"]
                move,reason=select(a,b)
                counts[reason]+=1
                if reason=="ensemble":
                    order=sha256(f"{name}/{parent}/{action}".encode()).hexdigest()
                    candidates.append(dict(rank=order,study=name,parent=parent,action=action,side=side,
                        opening=opening,originSeed=c["originSeed"],actions=[a["move"],move],jobs=[pair[i]["index"] for i in (0,1)]))
        selected=[];colors=Counter()
        for ex in sorted(candidates,key=lambda c:c["rank"]):
            if ex["opening"] in excluded or ex["originSeed"] in seeds or colors[ex["side"]]>=16:
                continue
            selected.append(ex)
            excluded.add(ex["opening"]);seeds.add(ex["originSeed"]);colors[ex["side"]]+=1
        save(out/"selection.json",selected)
        cases={}
        for index,ex in enumerate(read(out/"selection.json")):
            root=ROOT/"results"/ex["study"];spec=read(root/"protocol.json")
            parent=spec["cases"][str(ex["parent"])]
            directory=ROOT/spec["discovery"]/parent["id"]
            branches=[root/f"branch-{i:04d}" for i in ex["jobs"]]
            events=[first_two(b) for b in branches]
            assert events[0][0]==events[1][0] and events[0][0]["move"]==parent["actions"][ex["action"]]
            assert [r[1]["move"] for r in events]==ex["actions"]
            id_=f"ensemble-{index:03d}"
            dest=out/id_
            dest.mkdir()
            event=events[0][0]
            prefix=read(directory/"prefix.json")+[dict(move=event["move"],elapsed=event["elapsed"])]
            save(dest/"prefix.json",prefix)
            for si,side in enumerate(("white","black")):
                before=read(directory/(side+"-private.json"))
                q=[next(req for req,_ in viewrpc(b/side) if req.get("op")=="observe") for b in branches]
                assert q[0]==q[1]
                own=dict(before["ownMoves"])
                if side==parent["side"]:
                    own[str(parent["ply"])]=event["move"]
                save(dest/(side+"-private.json"),dict(side=side,ownMoves=own,observations=[*before["observations"],q[0]["observation"]],clock=event["clocks"][si]))
            c=dict(index=index,id=id_,ply=parent["ply"]+1,side=ex["side"],originSeed=ex["originSeed"],opening=ex["opening"],
                   actions=ex["actions"],rootSeconds=max(r[1]["elapsed"] for r in events))
            b,_,clocks,private=position(dict(discovery=str(out.relative_to(ROOT))),c)
            assert observation(b,b.turn)==private[c["side"]]["observations"][-1] and 0<c["rootSeconds"]<clocks[int(not b.turn)]
            cases[str(index)]=c
        save(out/"cases.json",cases)
        report=dict(selected=len(selected),colors=colors,distinctSources=len({x["study"] for x in selected}),qualified=len(candidates),
                    reasons=counts,sufficient=len(selected)>=4 and len(colors)==2,originsSha256=sha(out/"cases.json"),designSha256=sha(DESIGN))
        save(out/"review.json",report);print(json.dumps(report))


if __name__=="__main__":
    main()
