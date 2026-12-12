"""Choose recorded private captures without inspecting their replies or result."""
import gzip,json,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.rc1_view_forecast.study import order,read,read_replay
from benchmarks.submission_composition.study import sha,save
from benchmarks.rc1_exchange_value.first_lead import index
LOCAL="local-rc1-recapture-2026-11-19-v1"
LINUX="sketch5-rc1-recapture-2026-11-19-v1"
PRICE=dict(p=1,n=3,b=3,r=5,q=9)

def costly(view,move):
    if len(move)!=4: return False
    a=view[index(move[:2])].lower();b=view[index(move[2:])].lower()
    return a in PRICE and b in PRICE and PRICE[a]>=PRICE[b]+2

def run():
    protocols=ROOT/"benchmarks/plans";out=ROOT/"results"/LOCAL
    directories=["sketch5-rc1-historical-population-2026-11-19-v1","sketch5-rc1-historical-replication-2026-11-19-v1","sketch5-v5-hard-deadline-reserve-2026-11-19-v1"]
    candidates=[]
    for name in directories:
        for d in sorted((ROOT/"results"/name/"match").iterdir()):
            spec=read(d/"spec.json")
            if spec["arm"]!=("candidate" if name==directories[-1] else "reserve"):continue
            side=spec["color"];seat=int(side=="black")
            command=read(d/"receipt.json")["commands"][seat]
            assert command[command.index("--brain")+1].endswith("/results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain")
            frames=read_replay(d/"replay.json.gz")["frames"]
            with gzip.open(d/(side+".jsonl.gz"),"rt") as f:
                traced=list(map(json.loads,f))
            turns=[];tactical={}
            for seq,row in enumerate(traced[:23],1):
                ply=2*(seq-1)+seat
                if row.get("decisionSource")!="search" or row.get("overflowUpdates") or not (0<row.get("positions",0)<=65536): break
                if ply+1>=len(frames): break
                move=frames[ply+1]["move"];assert move==row["move"]
                views=[f[side] for f in frames[0 if seq==1 else ply-1:ply+1]]
                turns.append(dict(turn=seq,previous="-" if seq==1 else frames[ply-1]["move"],views=views,
                                  bank=frames[ply]["clocks"][seat],count=row["positions"]))
                if seq>=4 and costly(views[-1],move): tactical[seq]=move
            if not tactical:continue
            selected=sorted(tactical,key=lambda t:order(LINUX,"turn",spec["id"],t))[:3]
            for t in selected:turns[t-1]["action"]=tactical[t]
            packet=dict(id=spec["id"],seed=int(command[command.index("--seed")+1]),side=side,turns=turns[:max(selected)])
            panel="v5" if name==directories[-1] else "historical"
            meta=dict(id=spec["id"],side=side,seed=spec["seed"],panel=panel,dir=str(d.relative_to(ROOT)),digest=sha(d/"replay.json.gz"))
            candidates.append((meta,packet))
    packets=[];metadata=[];per_panel=Counter();per_seed=Counter()
    for meta,packet in sorted(candidates,key=lambda c:order(LINUX,"game",c[0]["id"])):
        panel=meta["panel"];key=panel,meta["seed"]
        if per_panel[panel]>=24 or per_seed[key]>=2: continue
        per_panel[panel]+=1;per_seed[key]+=1;packets.append(packet);metadata.append(meta)
    packetfile=protocols/(LINUX+"-packets.json");save(packetfile,packets);save(out/"sources.json",metadata)
    old=read(protocols/"sketch5-rc1-king-risk-2026-11-19-v1.json")
    plan={k:old[k] for k in ("package","engine","resources","remoteHashes")}
    plan.update(id=LINUX,output="results/"+LINUX,packets=str(packetfile.relative_to(ROOT)),design=read(protocols/(LOCAL+".json")))
    plan["remoteHashes"]={k:old["remoteHashes"][k] for k in (plan["package"],plan["engine"])}
    pins=[k for k in old["hashes"] if not ("rc1-king-risk" in k or "/rc1_king_risk/" in k)]
    pins.extend([plan["packets"],str((protocols/(LOCAL+".json")).relative_to(ROOT)),"benchmarks/rc1_recapture_policy/study.py","benchmarks/rc1_recapture_policy/readout.hpp","benchmarks/rc1_recapture_policy/enroll.py","benchmarks/rc1_exchange_value/first_lead.py"])
    plan["hashes"]={k:sha(ROOT/k) for k in pins}
    save(protocols/(LINUX+".json"),plan)
    print("cases",dict(per_panel),"capture decisions",sum("action" in r for c in packets for r in c["turns"]))

if __name__=="__main__":run()
