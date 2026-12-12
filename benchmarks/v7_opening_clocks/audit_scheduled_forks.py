"""Recompute time use and paired scores of completed timing forks from each raw replay."""
import gzip
from hashlib import sha256
import json
from statistics import median

from benchmarks.compute_slot import ROOT
from benchmarks.v6_phase_clock.matrix import interval

STUDY=ROOT/"results/sketch5-v7-scheduled-opening-200-2026-11-22-v1/forks"


def read(path):
    if path.suffix==".gz":
        with gzip.open(path,"rt") as f:return json.load(f)
    return json.loads(path.read_bytes())


def review():
    roster=read(STUDY/"roster.json")
    complete=(STUDY/"result.json").is_file()
    source=STUDY/"closed.jsonl"
    raw=source.read_bytes()
    closed=[json.loads(x) for x in raw.splitlines()]
    assert all(r["ok"] for r in closed)
    ids={r["row"]["spec"]["id"] for r in closed}
    assert len(ids)==len(closed)
    closed_order={r["row"]["spec"]["id"]:i for i,r in enumerate(closed)}
    scored=[]; excluded=[]
    for s in roster:
        if s["id"] not in ids:continue
        d=STUDY/s["id"];receipt=read(d/"audited.json")
        assert receipt["spec"]==s and receipt==next(r["row"] for r in closed if r["row"]["spec"]==s)
        if not receipt["eligible"]:
            excluded.append(dict(id=s["id"],reason=receipt["reason"])); continue
        origin=read(d/"origin.json.gz")["frames"]
        side=s["side"];h=len(origin)-1
        assert h==2*(s["turn"]-1)+side
        assert all(abs(a-b)<=.00000051 for a,b in zip(origin[-1]["clocks"],receipt["clocks"],strict=True))
        rows={}
        for idx,b in enumerate(receipt["branches"]):
            dose=b["dose"];assert dose==s["order"][idx]
            fname=d/f"branch-{idx}-{dose}.json.gz"
            replay=read(fname);frames=replay["frames"];outcome=replay["outcome"]
            assert frames[:h+1]==origin and outcome==b["outcome"]
            for a,z in zip(frames[h:], frames[h+1:]):
                mover=a["ply"]%2
                assert z["clocks"][1-mover]==a["clocks"][1-mover] and 0<=z["clocks"][mover]<=a["clocks"][mover]+2.00001
            pts={"1-0":1.,"0-1":0.,"1/2-1/2":.5}[outcome["result"]]
            pts=1.-pts if side else pts
            assert b["points"]==pts and frames[h+1]["move"]==b["first"]["move"]
            rows[dose]=dict(points=pts,failed=outcome.get("failedSide"),move=frames[h+1]["move"],
                charged=frames[h]["clocks"][side]+2-frames[h+1]["clocks"][side],
                iterations=b["first"].get("iterations"),search=b["first"].get("searchSeconds"),
                replay=sha256(fname.read_bytes()).hexdigest())
        assert set(rows)=={0,1,2,4}
        scored.append(dict(id=s["id"],turn=s["turn"],side=side,branches=rows))
    panels={}
    for dose in (0,1,2,4):
        # The published paired bootstrap draws indices in ledger completion order.
        ordered=sorted(scored,key=lambda r:closed_order[r["id"]])
        pairs=[(r["branches"][0],r["branches"][dose]) for r in ordered]
        if not pairs:continue
        diff=[b["points"]-a["points"] for a,b in pairs]
        panels[dose]=dict(points=sum(b["points"] for a,b in pairs),n=len(pairs),
            changes=sum(b["move"]!=a["move"] for a,b in pairs),forfeits=sum(bool(b["failed"]) for a,b in pairs),
            extraSecondsMedian=median(b["charged"]-a["charged"] for a,b in pairs),gain=interval(diff) if complete else None,
            pointsByTurn={t:sum(r["branches"][dose]["points"] for r in scored if r["turn"]==t) for t in (5,13,21)})
    if complete:
        result=read(STUDY/"result.json")
        assert len(roster)==len(ids)==result["origins"]==24
        for dose,p in panels.items():
            b=result["scores"][str(dose)]
            assert p["points"]==b["total"] and p["n"]==b["n"] and p["gain"]==b["gain"]
    return dict(complete=complete,closed=len(closed),total=len(roster),excluded=excluded,panels=panels,
                matched=scored,ledgerHash=sha256(raw).hexdigest())


if __name__=="__main__":
    data=review()
    name="local-v7-scheduled-forks-audit-"+str(data["closed"])+"-"+data["ledgerHash"][:10]+".json"
    path=ROOT/"results"/name
    if path.exists():assert read(path)==json.loads(json.dumps(data))
    else:
        with path.open("x") as f:json.dump(data,f,indent=2)
    print(path.name,data["closed"],data["panels"])
