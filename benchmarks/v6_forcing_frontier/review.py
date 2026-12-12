"""Independent replay, activation and private coverage audit."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_belief_parallel.playing import audit_replay

def read(path):
    return json.loads(path.read_bytes())

def review(out):
    protocol=read(out/"protocol.json")
    assert hashlib.sha256((out/"brain").read_bytes()).hexdigest()==read(out/"build.json")["binary"]
    tally={};report=read(out/"safety-summary.json");roster=read(out/"safety-fixtures.json")
    for arm in ("leaf","frontier","control"):
        records=[r for r in roster if r["arm"]==arm]
        totals=Counter();points=0;forfeits=0;plies=0
        assert len(records)==8 and len({(r["seed"],r["color"]) for r in records})==8
        for spec in records:
            dest=out/"safety"/spec["id"]
            receipt=read(dest/"receipt.json")
            assert receipt["clock"]==[15,1]
            for side,cmd in zip(("white","black"),receipt["commands"],strict=True):
                mode=arm if side==spec["color"] else "control"
                assert "FOW_FORCING_FRONTIER="+mode in cmd
                brain=cmd[cmd.index("--brain")+1];path=protocol["output"]+"/brain" if side==spec["color"] else protocol["reserveBrain"]
                assert brain.endswith("/"+path) and int(cmd[cmd.index("--seed")+1])==spec[side+"Seed"]
            with gzip.open(dest/"replay.json.gz","rt") as f:game=json.load(f)
            audit_replay(game,[15,1])
            white={"1-0":1.,"1/2-1/2":.5,"0-1":0.}[game["result"]];points+=white if spec["color"]=="white" else 1-white
            forfeits+=bool(game.get("failedSide"));plies+=len(game["frames"])-1
            moves=[f["move"] for f in game["frames"][1+int(spec["color"]=="black")::2]]
            with gzip.open(dest/(spec["color"]+".jsonl.gz"),"rt") as f:rows=list(map(json.loads,f))
            assert [r["move"] for r in rows]==moves
            for r in rows:
                if r["decisionSource"]=="search":
                    for k in ("correctedLeaves","verifiedLeaves","frontierScans","frontierExpanded"):totals[k]+=r[k]
        assert points==report[arm]["points"] and forfeits==report[arm]["forfeits"]
        assert all(v==report[arm]["metrics"][k] for k,v in totals.items())
        tally[arm]=dict(scores=points,forfeits=forfeits,plies=plies,metrics=dict(totals))
    sealed=[]
    for f in sorted(out.glob("private-*.json")):
        item=read(f);c=item["case"];r=item["receipt"];a=item["audit"]
        folder=ROOT/c["folder"]
        with gzip.open(folder/(c["side"]+".jsonl.gz"),"rt") as trace:
            actual=next(x for x in map(json.loads,trace) if x["decision"]==c["turn"])
        assert a["full"]["total"]==r["positions"]==actual["positions"] and a["paths"]["total"]==r["rootWorlds"]
        sealed.append(dict(game=folder.name,turn=c["turn"],original=c["action"],reconstructed=r["choice"],
                           reply=c["reply"],support={k:(v["forcing"]/v["total"] if v["total"] else None) for k,v in a.items() if isinstance(v,dict)},
                           expanded=a["paths"]["expandedForcing"],paths=a["paths"]["forcing"]))
    return dict(verified=tally,private=sealed)

if __name__=="__main__":
    print(json.dumps(review(Path(sys.argv[1])),indent=2))
