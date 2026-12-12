"""Isolate the first small-belief recapture in four frozen v6 private streams."""
import gzip
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import sha,save
from benchmarks.v6_streamed_search.study import packets,Worker,wire

def roster(folders):
    chosen=[];seen=set();counts={"white":0,"black":0}
    for f in sorted(folders):
        g=json.loads((f/"score.json").read_bytes());side="white" if g["color"]=="black" else "black"
        if counts[side]>=2 or g["seed"] in seen:continue
        frames=json.load(gzip.open(f/"replay.json.gz","rt"))["frames"]
        trace=list(map(json.loads,gzip.open(f/(side+".jsonl.gz"),"rt")))
        for i,r in enumerate(trace,1):
            if r["decisionSource"]!="search" or r["decision"]!=i: break
            ply=2*(i-1)+int(side=="black")
            if ply==0 or r["positions"]>32 or i>23:continue
            friendly="NBRQ" if side=="white" else "nbrq"
            enemy="pnbrqk" if side=="white" else "PNBRQK"
            a,b=frames[ply-1][side],frames[ply][side]
            lost=[j for j in range(64) if a[j] in friendly and b[j] in enemy]
            if len(lost)!=1:continue
            case=dict(folder=str(f.relative_to(ROOT)),side=side,turn=i)
            seed,history=packets(case)
            square="abcdefgh"[lost[0]%8]+str(lost[0]//8+1)
            if not any(m[2:4]==square for m in history[-1][3]):continue
            chosen.append(dict(**case,square=square,bank=history[-1][2],actorSeed=seed))
            counts[side]+=1;seen.add(g["seed"]);break
        if len(chosen)==4:break
    assert counts=={"white":2,"black":2}
    return chosen

def run(binary,out):
    out.mkdir(exist_ok=False)
    archives=ROOT/"results/sketch5-v6-covered-solve-2026-11-21-v1/match"
    cases=roster(d for d in archives.iterdir() if (d/"score.json").exists())
    engine=ROOT/"reference/assets/stockfish14"
    save(out/"manifest.json",dict(cases=cases,binary=sha(binary),engine=sha(engine),rounds=24))
    for i,c in enumerate(cases):
        seed,stream=packets(c)
        args=SimpleNamespace(brain=binary,seed=seed,engine=engine,rounds=24)
        history={}
        for arm in ("control","recapture"):
            with patch.dict(os.environ,{"FOW_MISTY_ISSUE":arm}):
                bot=Worker(args,"candidate",c["side"][0])
            turns=[]
            try:
                for seq,(own,views,bank,legal) in enumerate(stream,1):
                    end=time.monotonic()+90
                    bot.send(wire(seq,own,"-",bank,end,views))
                    row=bot.read(end)
                    assert row["choice"] in legal
                    turns.append(row)
            finally:bot.close()
            history[arm]=turns
        fields=("choice","positions","strategy","iterations","expansions","rootWorlds")
        same=all(all(a[k]==b[k] for k in fields) for a,b in zip(history["control"][:-1],history["recapture"][:-1],strict=True))
        row={a:history[a][-1] for a in history}
        save(out/f"case-{i}.json",dict(case=c,priorDecisionsAgree=same,results=row))
        print(c["side"],c["turn"],same,row["recapture"]["recaptureChanges"],row["control"]["choice"],row["recapture"]["choice"],flush=True)

if __name__=="__main__":
    with compute_slot("v6-Misty-private-recapture-replay"):
        run(Path(sys.argv[1]).resolve(),ROOT/"results/local-v6-misty-recapture-replays-2026-11-21-v1")
