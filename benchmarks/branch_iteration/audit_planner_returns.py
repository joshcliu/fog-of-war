"""Independently replay private actor traffic, resources, clock charges and sealed planner interventions."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import observation, outcome, position_key
from benchmarks.branch_iteration.planner_returns import audit
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.correction_returns.branch import position
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read,save,sha
from research.observation_planner import legal


def channel(folder,private,receipt):
    stream=viewrpc(folder)
    call,reply=next(stream)
    assert call=={"side":private["side"]} and reply["ready"]
    call,reply=next(stream)
    payload={k:private[k] for k in ("ownMoves","observations")}
    assert call==dict(op="restore",seconds=120.,**payload)
    assert reply["complete"] and reply["observation"]==private["observations"][-1]
    assert receipt==dict(history=digest(payload),updates=digest(reply["updates"]),worlds=reply["worlds"])
    return stream


def wire_check(plan,root,job):
    branch=root/f"branch-{job['index']:04d}"
    result=read(branch/"result.json")
    assert result["status"]=="complete" and result["job"]==job
    assert read(branch/"execution/execution.json")["returncode"]==0
    case=plan["cases"][str(job["parent"])]
    board,reps,clocks,private=position(plan,case)
    streams={n=="white":channel(branch/n,history,result["receipt"][n]) for n,history in private.items()}
    terminals=Counter()
    with (branch/"moves.jsonl").open() as f:
        for step,line in enumerate(f):
            e=json.loads(line)
            assert outcome(board,reps) is None
            if step:
                for side,stream in streams.items():
                    q,r=next(stream)
                    assert q==dict(op="observe",observation=observation(board,side)) and r["queued"]>0
            side=board.turn;idx=int(not side);q,r=next(streams[side]);a=e["move"]
            if step==0:
                assert q==dict(op="force",move=a) and r["forced"]==a==case["actions"][job["action"]]
                assert e["source"]=="forced" and e["elapsed"]==case["rootSeconds"]
            else:
                assert q==dict(op="play",clock=clocks[idx],increment=2.,iterations=None)
                assert r["move"]==a and r["row"]["source"]==e["source"] and r["observation"]==observation(board,side)
                assert r["legal"]==list(legal(board)) and r["ply"]==case["ply"]+step
                assert e["elapsed"]<=r["row"]["budgetSeconds"]+.35
            assert a in legal(board) and 0<=e["elapsed"]<clocks[idx]
            clocks[idx]+=2.-e["elapsed"]
            assert e["clocks"]==clocks
            terminals[e["source"]]+=1
            board.push_uci(a);reps[position_key(board)]+=1
    assert sum(terminals.values())==result["plies"] and result["clocks"]==clocks
    assert outcome(board,reps)==(result["result"],result["reason"])
    for n in private:
        q,r=next(streams[n=="white"])
        assert q=={"op":"close"} and r["closed"] and next(streams[n=="white"],None) is None
        assert read(branch/n/"exit.json")["returncode"]==0
    return terminals


def verify(path):
    p=read(path);root=ROOT/p["output"];assert read(root/"protocol.json")==p
    pins=read(root/"pins.json");assert all(pins[k]==v for k,v in {**p["hashes"],**p["remoteHashes"]}.items())
    available={k:v for k,v in pins.items() if (ROOT/k).is_file()}
    for k,v in available.items():assert sha(ROOT/k)==v,k
    totals=Counter()
    for j in p["jobs"]:totals.update(wire_check(p,root,j))
    computed=audit(p,root)
    assert computed==read(root/"review.json") and computed["sources"]==totals
    receipt=dict(cleanExits=2*len(p["jobs"]),privateBranches=len(p["jobs"]),sources=totals,
                 localHashes=len(available),remoteRegistered=len(pins),protocol=sha(path),runner=sha(Path(__file__)))
    for name,record in (("wire-review.json",receipt),("independent-review.json",computed)):
        f=root/name
        if f.exists():assert read(f)==record
        else:save(f,record)
    print(json.dumps(dict(privateBranches=len(p["jobs"]),verifiedPlies=totals.total(),scores=computed["scores"])))


if __name__=="__main__":
    with compute_slot("independent terminal intervention audit"):
        verify(Path(sys.argv[1]))
