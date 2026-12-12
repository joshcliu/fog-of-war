"""Reconstruct every level-or-ahead, normally searched focal loss with a real escape."""
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from benchmarks.v6_risk_reconciliation.review import ROOT, read, referee

PANEL=ROOT/"results/local-v6-private-king-losses-2026-11-21-v1.json"


def reconstruct(game, source, binary):
    seat=game["losingSeat"]
    white=seat=="white"
    folder=ROOT/source/"match"/game["id"]
    spec=read(folder/"spec.json")
    with gzip.open(folder/"replay.json.gz","rt") as f:
        frames=json.load(f)["frames"]
    ply=game["ply"]
    board=referee.FowBoard()
    packets=[]
    for i,frame in enumerate(frames[:ply+1]):
        assert referee.observation(board,white)==frame[seat]
        packets.append("view "+frame[seat])
        if board.turn==white:
            packets.append(f"turn {frame['clocks'][int(not white)]}")
            if i<ply:packets.append("move "+frames[i+1]["move"])
        if i<ply:board.push(board.parse_uci(frames[i+1]["move"]))
    packets.append(f"query {ply} 2261190301")
    output=subprocess.check_output([binary,seat,str(spec[seat+"Seed"])],input="\n".join(packets)+"\n",text=True)
    header,*lines=output.splitlines()
    _,p,n,k,cap,restores=header.split()
    assert int(p)==ply and len(lines)==int(k)
    legal={m.uci() for m in referee.fow_moves(board)}
    moves=Counter()
    for line in lines:
        _,_,payload=line.split(" ",2)
        signatures,_=payload.split("|")
        risky={x.split(".")[0] for x in signatures.split(",") if x}
        assert risky<=legal
        moves.update(risky)
    return dict(id=game["id"],seat=seat,ply=ply,chosen=game["chosen"],
                materialBefore=game["materialBefore"],archivePool=game["positions"],pool=int(n),sample=int(k),
                overflowUpdates=int(cap),restores=int(restores),realSafeMoves=game["safe"],
                riskCountByMove={a:moves[a] for a in sorted(legal)},independentSeed=2261190301)


if __name__=="__main__":
    panel=read(PANEL)
    cases=[r for r in panel["gamesReviewed"] if r.get("focalLost") and r.get("safe")
           and r["materialBefore"]>=0 and r.get("decisionSource")=="search"]
    with tempfile.TemporaryDirectory() as tmp:
        binary=Path(tmp)/"pool"
        base=ROOT/"results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources"
        subprocess.run(["c++","-O3","-std=c++17","-I",base,
                        ROOT/"benchmarks/v6_invisible_forks/pool.cpp","-o",binary],check=True)
        rows=[reconstruct(g,panel["source"],binary) for g in cases]
    with Path(sys.argv[1]).open("x") as f:
        json.dump(dict(parent=str(PANEL.relative_to(ROOT)),cases=rows),f,indent=2);f.write("\n")
    for r in rows:print(r["id"],r["chosen"],r["riskCountByMove"][r["chosen"]],"/",r["sample"],"pool",r["pool"])
