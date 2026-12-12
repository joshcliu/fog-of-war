"""Replay each selected seat's private history and audit one exchange with the referee."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_common_action.material_review import count_material

HERE=Path(__file__).resolve().parent
BASE=ROOT/"results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources"
PANEL=ROOT/"results/sketch5-v6-common-action-2026-11-21-v1/match"
REVIEW=ROOT/"results/local-v6-common-action-2026-11-21-v1/material-trajectories.json"
OUT=ROOT/"results/local-v6-exchange-coverage-2026-11-21-v1"


def seal(name,data):
    with (OUT/name).open("x") as f:print(json.dumps(data,indent=2),file=f)


def replay(case):
    return json.loads(gzip.decompress((PANEL/case["id"]/"replay.json.gz").read_bytes()))


def private_packet(frames, side, ply):
    data=[]
    name="white" if side else "black"
    for i in range(ply-1):
        data.append("VIEW "+frames[i][name])
        if (i%2==0)==side and i<ply-2:
            data.append("OWN "+frames[i+1]["move"])
    data.append("GRADE "+frames[ply-1]["move"])
    return "\n".join(data)+"\n"


def forecast(case):
    t=case["firstSustained"];frames=replay(case)["frames"]
    packet=private_packet(frames,case["side"]=="white",t["ply"])
    p=subprocess.run([OUT/"probe",case["side"]],input=packet,text=True,capture_output=True,timeout=240,check=True)
    lines=p.stdout.splitlines()
    r=dict(id=case["id"],arm=case["arm"],side=case["side"],ply=t["ply"],reportedBoards=t["boards"],
           packetHash=hashlib.sha256(packet.encode()).hexdigest())
    if lines[0].startswith("STOP "):return dict(**r,stopped=lines[0][5:])
    status,*vals=lines[0].split()
    assert status=="OK"
    r.update(zip(("boards","sample","kingExposure","anyCapture","anyThreePawnLoss"),map(int,vals),strict=True))
    r["replies"]={m:list(map(int,(a,b))) for m,a,b in (line.split() for line in lines[1:])}
    return r


def grade(case,prediction):
    game=replay(case); t=case["firstSustained"];i=t["ply"];frames=game["frames"]
    raw=t["reply"]
    side=case["side"]=="white"
    b=referee.FowBoard()
    for f in frames[1:i-1]:b.push_uci(f["move"])
    own=b.parse_uci(t["own"]);b.push(own)
    orig=count_material(frames[i-2]["board"],side)
    assert not b.is_attacked_by(b.turn,b.king(side))
    reply=b.parse_uci(raw);assert reply in referee.fow_moves(b);b.push(reply)
    assert not b.is_attacked_by(side,b.king(not side))
    best=count_material(frames[i]["board"],side);escapes=[]
    for action in referee.fow_moves(b):
        if not b.is_capture(action) or action.to_square!=reply.to_square:continue
        child=b.copy();child.push(action)
        if not child.is_attacked_by(not side,child.king(side)):
            escaped=count_material(referee.make_frame(child,[1,1])["board"],side)
            best=max(best,escaped);escapes.append(action.uci())
    x=dict(id=case["id"],played=t["own"],observedReply=raw,trueBestStaticNet=best-orig,
           legalRecaptures=escapes)
    if "boards" in prediction:
        n=prediction["sample"];a,b=prediction["replies"].get(raw,[0,0])
        x.update(observedReplyShare=a/n,observedThreePawnLossShare=b/n,anyThreePawnLossShare=prediction["anyThreePawnLoss"]/n)
        if prediction["boards"]==n:
            assert a>0
            if best<=orig-3:assert b>0
    return x


def main():
    with compute_slot("Exact private replay of V6 material losses"):
        OUT.mkdir(exist_ok=False)
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",BASE,HERE/"probe.cpp","-o",OUT/"probe"],check=True)
        selected=[]
        for c in json.loads(REVIEW.read_bytes())["cases"]:
            t=c["firstSustained"]
            if not (c["points"]==0 and t and t.get("movedVictim") and t["source"]=="search"):continue
            frames=replay(c)["frames"];i=t["ply"]
            if max(count_material(f["board"],c["side"]=="white") for f in frames[i:i+6])<=t["materialBefore"]-3:
                selected.append(c)
        paths=[HERE/"probe.cpp",HERE/"study.py",HERE/"design.md",BASE/"belief.cpp",REVIEW,OUT/"probe",
               ROOT/"vendor/mit-starter/referee.py",*[PANEL/c["id"]/"replay.json.gz" for c in selected]]
        seal("inputs.json",dict(games=[c["id"] for c in selected],pins={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}))
        with ThreadPoolExecutor(max_workers=2) as pool: preds=list(pool.map(forecast,selected))
        seal("private-forecasts.json",preds)
        audit=[grade(c,p) for c,p in zip(selected,preds,strict=True)]
        seal("revealed-replies.json",audit)
        print(json.dumps([dict(id=p["id"],reason=p.get("stopped"),boards=p.get("boards"),mass=a.get("observedReplyShare")) for p,a in zip(preds,audit)]))

if __name__=="__main__":main()
