"""Mechanism check from private traces of both players on exactly the same realized board."""
from collections import Counter
import gzip
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from benchmarks.v7_hidden_mobility.endings import referee, chess, ROOT
from benchmarks.compute_slot import compute_slot

def fork(probe,game,color,turn,actions):
    ply=2*turn+(color=="black")
    frames=game["frames"]
    b=referee.FowBoard()
    repetitions=Counter([referee.position_key(b)])
    for f in frames[1:ply+1]:
        b.push(chess.Move.from_uci(f["move"]))
        repetitions[referee.position_key(b)]+=1
    assert b.turn==(color=="white")
    branches=[]
    for action in actions:
        move=chess.Move.from_uci(action)
        assert move in referee.fow_moves(b)
        child=b.copy();child.push(move);branches.append(child)
    assert referee.observation(branches[1],color=="white")==frames[ply+1][color]
    if any(referee.outcome(ch,repetitions+Counter([referee.position_key(ch)])) for ch in branches):
        return {"status":"terminal"}
    result={}
    for seat in ("white","black"):
        lines=[]
        for i,f in enumerate(frames[:ply+1]):
            lines.append(f[seat])
            if i%2==(seat=="black") and i<ply:lines.append("move "+frames[i+1]["move"])
        lines+=["fork"]+[referee.observation(ch,seat=="white") for ch in branches]
        role="mover" if seat==color else "receiver"
        try:
            r=subprocess.run([probe,role,seat,*actions,"v7"],input="\n".join(lines)+"\n",text=True,
                      stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=100,check=True)
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as error:
            result[role]=str(error)
            continue
        result[role]=list(map(int,r.stdout.split())) if r.stdout.strip()!="censored" else "censored"
    return result

def run(base,dest):
    if dest.exists():raise FileExistsError(dest)
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        binary=Path(tmp)/"probe"
        subprocess.run(["c++","-O3","-std=c++17","-I",base/"sources",Path(__file__).with_name("pair_views.cpp"),"-o",binary],check=True)
        for f in sorted((base/"match").glob("v7-*-challenger-*/audited.json")):
            spec=json.loads(f.read_bytes());color=spec["color"]
            with gzip.open(f.parent/(color+".jsonl.gz"),"rt") as stream:ts=[json.loads(l) for l in stream]
            active=next(((i,r) for i,r in enumerate(ts) if i>=len(spec["opening"])//2 and r.get("mobilitySwitch")),None)
            row=dict(game=spec["id"],status="no switch")
            if active:
                i,r=active
                with gzip.open(f.parent/"replay.json.gz","rt") as g:game=json.load(g)
                moves=[r["mobilityOriginal"],r["move"]]
                row.update(status="switch",turn=i+1,actions=moves,ownPredicted=r["ownBitsDelta"],opposingPredicted=r["opponentBitsDelta"])
                row.update(fork(binary,game,color,i,moves))
            rows.append(row)
    assert len(rows)==24
    summary={}
    for role in ("mover","receiver"):
        pairs=[r[role][1:] for r in rows if isinstance(r.get(role),list) and min(r[role][1:])>0]
        ratios=[c/n for n,c in pairs]
        summary[role]=dict(eligible=len(pairs),larger=sum(x>1 for x in ratios),equal=sum(x==1 for x in ratios),
                           smaller=sum(x<1 for x in ratios),medianRatio=statistics.median(ratios) if ratios else None)
    dest.write_text(json.dumps(dict(summary=summary,games=rows),indent=2)+"\n");print(summary,flush=True)
if __name__=="__main__":
    with compute_slot("Rebuild paired next observations for opportunity audit"):run(Path(sys.argv[1]),Path(sys.argv[2]))
