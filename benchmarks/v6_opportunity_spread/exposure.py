"""Count exact compatible king exposures at the last ordinarily searched move in eligible losses."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_exchange_coverage.study import private_packet

BASE=ROOT/"results/sketch5-v6-opportunity-spread-2026-11-21-v1"
OUT=ROOT/"results/local-v6-opportunity-spread-2026-11-21-v1"


def case(folder,binary):
    s=json.loads((folder/"score.json").read_bytes())
    side=s["color"]
    game=json.loads(gzip.decompress((folder/"replay.json.gz").read_bytes()))
    frames=game["frames"]
    ply=len(frames)-1
    if s["points"]!=0 or game["reason"]!="King capturable": return None
    assert bool(ply%2)==(side=="white")
    rows=list(map(json.loads,gzip.open(folder/(side+".jsonl.gz"),"rt")))
    row=next((r for r in rows if r["decision"]==1+(ply-1)//2),{})
    record=dict(id=s["id"],arm=s["arm"],side=side,ply=ply)
    if row.get("decisionSource")!="search": return record|{"status":"missing-or-standby"}
    if row.get("overflowUpdates") or row["positions"]>10000 or max(r.get("positions",0) for r in rows)>100000:
        return record|{"status":"outside-exact-replay-budget"}
    packet=private_packet(frames,side=="white",ply+1)
    result=subprocess.run([binary,side],input=packet,text=True,capture_output=True,timeout=120,check=True)
    lines=result.stdout.splitlines()
    if lines[0].startswith("STOP "):return record|{"status":lines[0]}
    flag,n,forced=lines[0].split()
    assert flag=="OK" and int(n)==row["positions"]
    risks={move:int(count) for move,count in (line.split() for line in lines[1:])}
    chosen=frames[ply]["move"]
    assert row["move"]==chosen
    record.update(status="exact",boards=int(n),unavoidableEvenWithTruth=int(forced),chosen=chosen,exposed=risks[chosen],
                  minimum=min(risks.values()),safeOnEveryBoard=[a for a,v in risks.items() if v==0],
                  moveCounts=risks,bank=row["bank"],roots=row["rootWorlds"],
                  inputSHA256=hashlib.sha256(packet.encode()).hexdigest())
    # Independently check the played position and full legal menu only after estimating on the private packet.
    b=referee.FowBoard()
    for f in frames[1:ply]: b.push_uci(f["move"])
    assert referee.observation(b,b.turn)==frames[ply-1][side]
    assert {m.uci() for m in referee.fow_moves(b)}==risks.keys()
    for a,v in risks.items():
        b.push_uci(a)
        attacked=bool(b.king(b.turn) is not None and b.is_attacked_by(b.turn,b.king(not b.turn)))
        if v==0: assert not attacked
        if v==int(n) or a==chosen: assert attacked
        b.pop()
    return record


def main(mode):
    src=Path(__file__).with_suffix(".cpp")
    binary=OUT/"exposure"
    if mode=="example":
        if binary.exists():raise FileExistsError(binary)
        subprocess.run(["c++","-std=c++17","-O3","-I",ROOT/"results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources",
                        src,"-o",binary],check=True)
        cases=[BASE/"match/spread-2190735014-white"]
    elif mode=="all":
        assert (BASE/"match-summary.json").exists()
        cases=sorted((BASE/"match").iterdir())
    else: raise ValueError(mode)
    rows=[c for p in cases if (p/"score.json").exists() and (c:=case(p,binary)) is not None]
    report=dict(core=hashlib.sha256(binary.read_bytes()).hexdigest(),cases=rows)
    with (OUT/("terminal-exposures-"+mode+".json")).open("x") as f:print(json.dumps(report,indent=2),file=f)
    print([(r["id"],r["exposed"],r["boards"],r["minimum"]) for r in rows if r["status"]=="exact"])


if __name__=="__main__":
    with compute_slot("Review opportunity-spread ending from private history"): main(sys.argv[1])
