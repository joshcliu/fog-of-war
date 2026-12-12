"""Run a paired first-move intervention against two real packaged defenders and audit its private traffic."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from referee import FowBoard, Bot, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.continuation_value.worker_v3 import Actor
from benchmarks.correction_returns import branch
from benchmarks.correction_returns.study import hardware,execution,verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read,save,sha


def qualify(p,folder,slots):
    view=observation(FowBoard(),True)
    for label,payload in p["defenders"].items():
        target=folder/label
        target.mkdir()
        seed=p["seedBase"]-10
        cmd=[str(ROOT/p["nativePython"]),"-I","-S","-B",str(ROOT/payload/"launch.py"),"--seed",str(seed),"--metrics",str(target/"wire.jsonl")]
        bot=Bot(cmd,True,180.,2.)
        try:
            bot.observe(view,0)
            first,_=bot.move(180.)
        finally:
            bot.close()
        official=json.loads((target/"wire.jsonl").read_text().splitlines()[-1])
        actor=Actor(dict(python=p["nativePython"],payload=payload),"white",seed,target/"rpc",slots)
        try:
            history=actor.call(dict(op="restore",ownMoves={},observations=[view],seconds=120.),125.)
            response=actor.call(dict(op="play",clock=180.,increment=2.,iterations=None),9.)
            assert history["complete"] and response["legal"]==sorted(m.uci() for m in fow_moves(FowBoard()))
            assert response["move"]==first and (("liveBelief" in response["row"])==(label=="live"))
            for k in ("move","source","roots","currentWorlds","digest"):
                assert official[k]==response["row"][k],(label,k)
            save(target/"parity.json",dict(move=first,source=official["source"],payload=payload,live=label=="live"))
        finally:
            actor.close()


def play_one(p,j,folder):
    case=p["cases"][str(j["parent"])]
    def package_actor(spec,side,seed,destination,slots):
        key="live" if side==case["side"] else j["opponent"]
        return Actor(dict(spec,payload=p["defenders"][key]),side,seed,destination,slots)
    # The older branch driver has one path for packages and another for a source-tree Resolve bot.
    # Route both seats through its packaged actor path and select the exact immutable package above.
    with patch.object(branch,"Actor",package_actor):
        result=branch.run(p,case,dict(j,opponent="release"),folder)
    result["job"]=j
    save(folder/"result.json",result)


def audit(p,root):
    points={}
    receipts={}
    counts=Counter()
    for j in p["jobs"]:
        c=p["cases"][str(j["parent"])]
        folder=root/f"branch-{j['index']:04d}"
        r=read(folder/"result.json")
        counts.update(wire_check(p,root,j))
        for side in ("white","black"):
            label="live" if side==c["side"] else j["opponent"]
            cmd=read(folder/side/"command.json")
            assert cmd[cmd.index("--payload")+1].endswith("/"+p["defenders"][label])
            for call,reply in viewrpc(folder/side):
                if call.get("op")=="play":
                    assert ("liveBelief" in reply["row"])==(label=="live")
        k=j["parent"],j["opponent"],j["repeat"]
        pair=j["seed"],r["receipt"]
        assert receipts.setdefault(k,pair)==pair
        assert (*k,j["action"]) not in points
        points[(*k,j["action"])]={ "1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black"),"1/2-1/2":.5}[r["result"]]
    report={}
    rng=np.random.default_rng(p["seedBase"]+93)
    for cohort in ("development","transfer"):
        cases=[v for v in p["cases"].values() if v["proposal"]["cohort"]==cohort]
        by_op={}
        diffs=defaultdict(list)
        for op in p["opponents"]:
            total=[0.,0.]
            for c in cases:
                scores=[sum(points[c["index"],op,r,a] for r in range(p["repeats"])) for a in (0,1)]
                for a in (0,1): total[a]+=scores[a]
                diffs[c["originSeed"]].append((scores[1]-scores[0])/p["repeats"])
            by_op[op]=dict(native=total[0],exchange=total[1],outOf=len(cases)*p["repeats"])
        a=np.array([np.mean(diffs[k]) for k in sorted(diffs)])
        interval=np.quantile(a[rng.integers(len(a),size=(20000,len(a)))].mean(axis=1),[.025,.975]).tolist() if len(a) else []
        report[cohort]=dict(origins=len(cases),families=len(a),byOpponent=by_op,paired95=interval,
                             gain=float(a.mean()) if len(a) else None)
    transfer=report["transfer"]
    qualified=(transfer["families"]>=8 and transfer["paired95"][0]>0
               and all(x["exchange"]>x["native"] for x in transfer["byOpponent"].values()))
    return dict(games=len(points),playerExits=2*len(points),verifiedPlies=sum(counts.values()),sources=counts,
                cohorts=report,eligibleForPlayingPackage=qualified)


def run(p,path):
    out=ROOT/p["output"]
    with compute_slot(p["id"]) as lock:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        try:
            pinned={**p["hashes"],**p["remoteHashes"]}
            verify(pinned)
            save(out/"pins.json",pinned)
            slots=out/"startup-slots";slots.mkdir()
            for i in range(2):(slots/str(i)).touch()
            parity=out/"parity";parity.mkdir()
            hw=hardware(p)
            save(out/"hardware.json",hw)
            execution.LANES=hw["lanes"]
            import os
            original=os.sched_getaffinity(0)
            try:
                os.sched_setaffinity(0,hw["lanes"][0])
                qualify(p,parity,slots)
            finally:
                os.sched_setaffinity(0,original)
            def worker(idx,lane):
                folder=out/f"branch-{idx:04d}";folder.mkdir()
                cmd=[ROOT/p["python"],"-B",ROOT/p["runner"],"--plan",path,"--index",str(idx)]
                proc=execution.run_logged(cmd,folder/"execution",lane,timeout=p["branchWallSeconds"],slot_fd=lock)
                return dict(index=idx,ok=proc["returncode"]==0 and read(folder/"result.json")["status"]=="complete")
            def publish(r):
                with (out/"progress.jsonl").open("a") as stream:stream.write(json.dumps(r)+"\n")
            for indices in (list(range(4)),list(range(4,len(p["jobs"])))):
                rows=schedule(indices,hw["lanes"][:len(indices)],worker,publish)
                assert len(rows)==len(indices) and all(g["ok"] for g in rows),"inspect preserved branch failures"
                if indices[0]==0:
                    for i in indices:wire_check(p,out,p["jobs"][i])
                    for i in (0,2):
                        assert read(out/f"branch-{i:04d}/result.json")["receipt"]==read(out/f"branch-{i+1:04d}/result.json")["receipt"]
                    save(out/"pilots.json",rows)
            verify(pinned)
            save(out/"review.json",audit(p,out))
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)))
            raise


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--index",type=int)
    parser.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    plan=read(args.plan)
    if args.index is not None:
        play_one(plan,plan["jobs"][args.index],ROOT/plan["output"]/f"branch-{args.index:04d}")
    elif args.verify:
        with compute_slot("independent material-exchange replay verification"):
            root=ROOT/plan["output"]
            pins=read(root/"pins.json")
            assert read(root/"protocol.json")==plan and all(pins[k]==v for k,v in {**plan["remoteHashes"],**plan["hashes"]}.items())
            for k,v in pins.items():
                if (ROOT/k).is_file():assert sha(ROOT/k)==v,k
            result=audit(plan,root)
            assert result==read(root/"review.json")
            receipt=dict(plan=sha(args.plan),review=sha(root/"review.json"),games=result["games"],verifiedPlies=result["verifiedPlies"])
            if (root/"independent-review.json").exists():assert read(root/"independent-review.json")==receipt
            else:save(root/"independent-review.json",receipt)
            print(json.dumps(result))
    else:
        run(plan,args.plan.resolve())
