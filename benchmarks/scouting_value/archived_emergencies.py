"""Counterfactual check of two pre-existing emergency policies on recorded private turns."""
from collections import Counter, deque, defaultdict
from pathlib import Path
from time import monotonic
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,position_key,outcome
from benchmarks.misty_bridge.adapter import PrivateHistory
from benchmarks.misty_resilience import emergency
from benchmarks.misty_certified_emergency.policy import choose
from benchmarks.compute_slot import compute_slot
from benchmarks.scouting_value.study import read,save,checksum

PLAN=ROOT/"benchmarks/plans/local-archived-emergency-choices-2026-11-15-v1.json"


def source_cases(g,p):
    if g["group"]=="linux":
        log=Path(g["path"]).parent/"candidate.jsonl"
        return {r["ply"]:("traced",r["move"]) for r in map(json.loads,log.read_text().splitlines())
                if r["source"]=="emergency"}
    events={}
    for path in p["arenaTraces"].get(g["id"],[]):
        data=read(ROOT/path)
        for rec in data["records"]:
            if rec.get("source")=="emergency" and rec.get("move"):
                events[rec["ply"]]=("traced",rec["move"])
    for row in p["untracedExamples"]:
        if row["game"]==g["id"] and row["ply"] not in events:
            events[row["ply"]]=("hypothetical",row["move"])
    return events


def replay(g,p):
    selected=source_cases(g,p)
    if not selected:return []
    frames=read(ROOT/g["path"])["frames"]
    h=PrivateHistory(g["side"]=="white")
    recent=deque(maxlen=12);choices=[]
    for i,f in enumerate(frames[:-1]):
        h.accept(f[g["side"]])
        if i%2!=int(g["side"]=="black"):continue
        if i in selected:
            route,played=selected[i]
            moves=h.legal_moves(); names=tuple(m.uci() for m in moves)
            assert played==frames[i+1]["move"] and played in names
            switch,report=choose(h.current,h.side,names,played,"emergency",enabled=True,end=monotonic()+.020)
            other,second=emergency.choose(h,moves,recent,end=monotonic()+.020)
            assert switch in names and other.uci() in names
            choices.append(dict(game=g["id"],group=g["group"],path=g["path"],side=g["side"],route=route,ply=i,
                                moves=[played,switch,other.uci()],complete=[report["completed"],second["completed"]]))
        recent.append(frames[i+1]["move"])
    assert len(choices)==len(selected)
    return choices


def audit(r):
    b=FowBoard();reps=Counter({position_key(b):1})
    for f in read(ROOT/r["path"])["frames"][1:r["ply"]+1]:
        b.push_uci(f["move"]);reps[position_key(b)]+=1
    loss="1-0" if r["side"]=="black" else "0-1"
    safe=[]
    for m in r["moves"]:
        b.push_uci(m);k=position_key(b);reps[k]+=1
        result=outcome(b,reps)
        safe.append(result is None or result[0]!=loss)
        reps[k]-=1;b.pop()
    return dict(r,survive=safe)


def main():
    p=read(PLAN)
    for n,h in p["pins"].items():assert checksum(ROOT/n)==h,n
    out=ROOT/p["output"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    games=read(ROOT/p["census"])["games"]
    choices=[r for g in games for r in replay(g,p)]
    save(out/"private.json",choices)
    rows=[audit(r) for r in read(out/"private.json")]
    save(out/"audit.json",rows)
    groups=defaultdict(Counter)
    for r in rows:
        c=groups[r["group"]+"-"+r["route"]]
        c["turns"]+=1;c["originalFatal"]+=not r["survive"][0]
        for i,k in ((1,"certificate"),(2,"material")):
            c[k+"Changed"]+=r["moves"][i]!=r["moves"][0]
            c[k+"Saves"]+=r["survive"][i] and not r["survive"][0]
            c[k+"NewImmediateLosses"]+=not r["survive"][i] and r["survive"][0]
            c[k+"Incomplete"]+=not r["complete"][i-1]
    save(out/"result.json",dict(method="actual-board one-ply counterfactual, no new game outcomes",groups=groups))
    print(dict(groups))


if __name__=="__main__":
    with compute_slot("replay unchanged historic emergency policies on recorded failures"):
        main()
