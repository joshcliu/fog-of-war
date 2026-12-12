"""Verify opening interventions and estimate how much first-move selection transfers across seeds."""
from collections import Counter,defaultdict
from itertools import combinations
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_opening_rollouts.policy import Opening
from benchmarks.v6_opening_rollouts.selection import COLORS,rank,after_first,shortlist,freeze
from benchmarks.v6_opening_rollouts.study import first_moves

def read(p):return json.loads(p.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def verified_rows(out,stage,policies):
    plan=read(out/"protocol.json")
    assert digest(out/"protocol.json")==digest(ROOT/"benchmarks/plans"/(plan["id"]+".json"))
    cert=read(out/"qualification.json")
    assert digest(ROOT/plan["reserveBrain"])==plan["remoteHashes"][plan["reserveBrain"]]==cert["brain"]
    assert digest(out/"player.py")==cert["player"] and digest(out/"earlybook.py")==cert["policy"]
    assert cert["firstMoves"]==first_moves()
    fixtures=read(out/(stage+"-fixtures.json"))
    start,n=plan["stages"][stage]
    expected={(c,k,s) for s in range(start,start+n) for c in COLORS for k in policies[c]}
    assert len(fixtures)==len(expected) and {(r["color"],r["arm"],r["seed"]) for r in fixtures}==expected
    rows=[]
    observed=Counter()
    for spec in fixtures:
        color,arm,seed=spec["color"],spec["arm"],spec["seed"]
        assert spec["stage"]==stage and spec["policy"]==policies[color][arm]
        white_seed=seed+(plan["seedOffset"] if (seed-start)%2 else 0)
        black_seed=seed+(0 if (seed-start)%2 else plan["seedOffset"])
        assert spec["whiteSeed"]==white_seed and spec["blackSeed"]==black_seed
        d=out/stage/spec["id"]
        assert read(d/"spec.json")==spec and read(d/"worker/execution.json")["returncode"]==0
        r=read(d/"score.json")
        g=json.loads(gzip.decompress((d/"replay.json.gz").read_bytes()))
        receipt=read(d/"receipt.json")
        assert receipt["clock"]==plan["clock"]==[180,2]
        audit_replay(g,receipt["clock"])
        assert g["id"]==r["id"]==spec["id"] and g[color]==arm
        other="black" if color=="white" else "white"
        assert g[other]=="submitted-v6"
        point=.5 if g["result"]=="1/2-1/2" else float((g["result"]=="1-0")==(color=="white"))
        assert r["points"]==point and r["failedSide"]==g.get("failedSide")
        frames=g["frames"]
        moves=[f["move"] for f in frames[1:]]
        assert r["plies"]==len(moves)
        book=Opening(color[0],spec["policy"])
        for idx,c in enumerate(COLORS):
            cmd=receipt["commands"][idx]
            assert cmd[cmd.index("--brain")+1].endswith("/"+plan["reserveBrain"])
            assert cmd[cmd.index("--engine")+1].endswith("/"+plan["stockfish"])
            assert cmd[cmd.index("--seed")+1]==str(spec[c+"Seed"])
            assert cmd[cmd.index("--role")+1]=="candidate" and cmd[cmd.index("--rounds")+1]=="0"
            if c==color:
                assert cmd[1].startswith("FOW_OPENING_BOOK=") and json.loads(cmd[1].split("=",1)[1])==spec["policy"]
                assert cmd[cmd.index("--brain")-1].endswith("/"+plan["output"]+"/player.py")
            else:
                assert not any(val.startswith("FOW_OPENING_BOOK=") for val in cmd)
                assert cmd[cmd.index("--brain")-1].endswith("/benchmarks/v5_deadline_reserve/player.py")
            trace=d/(c+".jsonl.gz")
            logs=[json.loads(line) for line in gzip.decompress(trace.read_bytes()).splitlines()] if trace.is_file() else []
            turns=moves[idx::2]
            assert len(turns)-1<=len(logs)<=len(turns)+int(c==g.get("failedSide"))
            if len(logs)<len(turns):observed["missingFinalTelemetry"]+=1
            changes=[]
            for j,(log,action) in enumerate(zip(logs,turns)):
                assert log["move"]==action
                if c==color and j<2:
                    ply=idx+2*j
                    sights=[f[c] for f in frames[max(0,ply-1):ply+1]]
                    choice,details=book.choose(sights,log["bookNative"],log["decisionSource"])
                    assert choice==action and all(log[k]==v for k,v in details.items())
                    if action!=log["bookNative"]:changes.append(j+1)
            if c==color:assert changes==r["changes"]
        observed["interventions"]+=int(bool(r["changes"]))
        observed["forfeits"]+=int(bool(r["failedSide"]))
        rows.append(r)
    summary=read(out/(stage+"-summary.json"))
    for color,arms in policies.items():
        for arm in arms:
            cell=[r for r in rows if r["color"]==color and r["arm"]==arm]
            assert summary[color][arm]==dict(games=len(cell),points=sum(r["points"] for r in cell),
                wdl=[sum(r["points"]==v for r in cell) for v in (1,.5,0)],
                forfeits=sum(bool(r["failedSide"]) for r in cell),changedGames=sum(bool(r["changes"]) for r in cell))
    return rows,observed

def review(out):
    rows,observed=verified_rows(out,"first",first_moves())
    assert len(rows)==336
    start,n=read(out/"protocol.json")["stages"]["first"]
    cert=read(out/"qualification.json")
    native=read(out/"first-summary.json")
    colors={}
    for c in COLORS:
        side=[r for r in rows if r["color"]==c]
        order,cells=rank([r for r in side if r["arm"]!="native"])
        for k in cert["firstMoves"][c]:
            panel=[r for r in side if r["arm"]==k]
            assert sum(r["points"] for r in panel)==native[c][k]["points"]
            assert native[c][k]["games"]==len(panel)==n
        seeds=list(range(start,start+n))
        heldOut=[]; controls=[];chosen=Counter()
        for train in combinations(seeds,4):
            training=set(train)
            prefer=rank([r for r in side if r["arm"]!="native" and r["seed"] in training])[0][0]
            heldOut.append(statistics.mean(r["points"] for r in side if r["arm"]==prefer and r["seed"] not in training))
            controls.append(statistics.mean(r["points"] for r in side if r["arm"]=="native" and r["seed"] not in training))
            chosen[prefer]+=1
        colors[c]=dict(trainingWinner=order[0],winnerPoints=native[c][order[0]]["points"],nativePoints=native[c]["native"]["points"],
                       splitChoices=chosen,splitHeldOutPointsRate=statistics.mean(heldOut),splitNativeRate=statistics.mean(controls),
                       pairedHoldoutDifference=statistics.mean(a-b for a,b in zip(heldOut,controls)))
    return dict(games=len(rows),audit=observed,colors=colors,
                splitNote="The 70 overlapping four/four partitions are a retrospective transfer diagnostic, not 70 independent tests.")

def review_followup(out,stage):
    ledger=[json.loads(line) for line in (out/"closed.jsonl").read_bytes().splitlines()]
    by_stage={name:[r for r in ledger if r["stage"]==name] for name in ("first","second","selection","match")}
    second=after_first(by_stage["first"])
    assert second==read(out/"second-policies.json")
    if stage=="second":
        policies=second
    else:
        candidates=shortlist(by_stage["second"],second)
        assert candidates==read(out/"selection-policies.json")
        if stage=="selection":
            policies=candidates
        else:
            chosen=freeze(by_stage["selection"],candidates)
            assert chosen==read(out/"locked.json") and any(v["policy"] for v in chosen.values())
            policies={c:{"challenger":chosen[c]["policy"],"native":{}} for c in COLORS}
    rows,observed=verified_rows(out,stage,policies)
    assert {r["id"]:r["points"] for r in rows}=={r["id"]:r["points"] for r in by_stage[stage]}
    summary=read(out/(stage+"-summary.json"))
    if stage=="second":
        selected=shortlist(rows,policies)
    elif stage=="selection":
        selected=freeze(rows,policies)
    else:
        selected={arm:sum(r["points"] for r in rows if r["arm"]==arm) for arm in ("challenger","native")}
    return dict(stage=stage,games=len(rows),audit=observed,cells=summary,selection=selected)

if __name__=="__main__":
    stage=sys.argv[2] if len(sys.argv)>2 else "first"
    if stage not in ("first","second","selection","match"):raise ValueError(stage)
    with compute_slot("Verify opening study replays, private decisions and outcomes: "+stage):
        out=Path(sys.argv[1]);res=review(out) if stage=="first" else review_followup(out,stage)
        path=ROOT/"results/local-v6-opening-rollout-audits-2026-11-21-v1"/(stage+"-complete.json")
        if path.exists():assert read(path)==res
        else:path.write_text(json.dumps(res,indent=2)+"\n")
        print(json.dumps(res))

