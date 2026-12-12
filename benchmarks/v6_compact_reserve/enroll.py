"""Freeze first-depletion private streams from published submitted-v6 match traces."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"results/local-v6-cold-enrollment-2026-11-20-v1"
BRAIN="/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain"


def read(path):
    return json.loads(path.read_text())


def eligible():
    for receipt in sorted((ROOT/"results").glob("sketch5-*-2026-11-*/match/*/receipt.json")):
        if not any(d in receipt.parts[-4] for d in ("2026-11-19","2026-11-20")):continue
        game=receipt.parent
        replay=game/"replay.json.gz"
        if not replay.is_file():continue
        cmds=read(receipt).get("commands")
        if not isinstance(cmds,list):continue
        for seat,command in enumerate(cmds):
            if "--brain" not in command or not command[command.index("--brain")+1].endswith(BRAIN):continue
            if "--role" not in command or command[command.index("--role")+1]!="candidate":continue
            side=("white","black")[seat]
            metrics=game/(side+".jsonl.gz")
            if not metrics.exists():continue
            with gzip.open(metrics,"rt") as f:rows=list(map(json.loads,f))
            trigger=next((i for i,r in enumerate(rows) if r.get("reserveAttempts",0)>0),None)
            if trigger is None or any(r["decisionSource"]!="search" for r in rows[:trigger]):continue
            row=rows[trigger]
            if row["reserveAttempts"]!=1:continue
            seq=trigger+1;ply=trigger*2+seat
            with gzip.open(replay,"rt") as f:frames=json.load(f)["frames"]
            if len(frames)<=ply:continue
            assert row["decision"]==seq and abs(row["bank"]-frames[ply]["clocks"][seat])<.011
            opening=hashlib.sha256(" ".join(f["move"] for f in frames[1:9]).encode()).hexdigest()
            wire=[];pending=[]
            for i,frame in enumerate(frames[:ply+1]):
                pending.append(frame[side])
                if i%2==seat:
                    wire.extend(["begin",*pending]);pending.clear()
                    if i!=ply:wire.extend(["turn","move "+frames[i+1]["move"]])
            wire.append("last")
            key=str(receipt.relative_to(ROOT))+side
            yield dict(key=hashlib.sha256(key.encode()).hexdigest(),opening=opening,
                       receipt=str(receipt.relative_to(ROOT)),side=side,decision=seq,bank=row["bank"],
                       nativeSeed=int(command[command.index("--seed")+1]),originalRecovered=bool(row["reserveSuccesses"]),
                       privateWire=wire)


if __name__=="__main__":
    OUT.mkdir(exist_ok=False)
    available=sorted(eligible(),key=lambda r:r["key"])
    seen=set();cases=[];counts={}
    for r in available:
        cell=(r["side"],r["originalRecovered"]);count=counts.get(cell,0)
        if count>=(2 if cell[1] else 4) or r["opening"] in seen:continue
        seen.add(r["opening"]);counts[cell]=count+1
        name="case-"+str(len(cases)+1).zfill(2)
        path=OUT/(name+".txt")
        path.write_text("\n".join(r.pop("privateWire"))+"\n")
        cases.append(dict(id=name,wire=str(path.relative_to(ROOT)),**r))
    (OUT/"manifest.json").write_text(json.dumps(dict(eligible=len(available),cases=cases,
        rule="Archived Nov 19-20 receipts using the frozen v6 binary in candidate role; first reserve call with no earlier emergency decision. Sort by SHA-256 of receipt path and side; one case per eight-ply opening, up to four failed and two successful historical rescues per color. Only private views and actual own moves cross the candidate wire."),indent=2)+"\n")
    print("eligible",len(available),"selected",counts)
