"""Seal the first new wide-menu intervention per independent frozen-opponent game."""
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.early_trap.policy import TrapOracle
from benchmarks.early_trap.wide import choose


def inspect(args):
    item,lib,cutoffs=args
    oracle=TrapOracle(lib)
    counts=Counter()
    for line in (ROOT/item["folder"]/"opponent.jsonl").open():
        row=json.loads(line)
        assert row["ply"]%2==int(item["side"]=="black")
        decision=choose(row,oracle,cutoffs)
        counts[decision["status"]]+=1
        if decision["action"]!=row["move"]:
            return dict(game=item,ply=row["ply"],actions=[row["move"],decision["action"]],decision=decision),counts
    return None,counts


def main(path):
    p=read(path)
    with compute_slot(p["id"]):
        dest=ROOT/p["output"]
        dest.mkdir(exist_ok=False)
        save(dest/"protocol.json",p)
        for k,v in {**p["hashes"],**p["remoteHashes"]}.items(): assert sha(ROOT/k)==v,k
        lib=dest/"wide-trap.so"
        command=["c++","-std=c++17","-O3","-shared","-fPIC","benchmarks/early_trap/trap.cpp","-o",str(lib)]
        subprocess.run(command,cwd=ROOT,check=True)
        save(dest/"hardware.json",dict(binarySha256=sha(lib),cpus=sorted(os.sched_getaffinity(0)),load=os.getloadavg(),command=command,workers=4))
        known=set()
        for s in read(ROOT/p["previousSeal"])["games"]:
            seq=read(ROOT/s["folder"]/"replay.json")["frames"]
            known.add((s["side"],tuple(f["move"] for f in seq[1:])))
        games=[]
        for name in p["cohorts"]:
            base=ROOT/"results"/name
            roster=read(base/"protocol.json")
            assert sha(base/"release/package-manifest.json")==p["manifestSha256"]
            for r in roster["games"]:
                if r["stage"]!="population" or r["opponent"]!="release": continue
                d=base/r["id"]/"game"
                side="white" if r["color"]=="black" else "black"
                auth=read(d/"opponent.launch.json")
                command=read(d/"commands.json")[int(side=="black")]
                assert str(command[4]).endswith("/"+name+"/release/launch.py") or any(x.endswith("/"+name+"/release/launch.py") for x in command)
                assert auth["seed"]==r["seed"]+1000000 and command[command.index("--seed")+1]==str(auth["seed"])
                frames=read(d/"replay.json")["frames"]
                key=side,tuple(f["move"] for f in frames[1:])
                if key in known: continue
                known.add(key)
                games.append(dict(id=r["id"],cohort=name,side=side,seed=r["seed"],folder=str(d.relative_to(ROOT))))
        cutoffs=read(ROOT/p["previousSeal"])["cutoffs"]
        offers=[]
        counts=Counter()
        with ProcessPoolExecutor(4) as pool:
            for offer,stats in pool.map(inspect,[(g,lib,cutoffs) for g in games]):
                counts.update(stats)
                if offer:offers.append(offer)
        ranked=sorted(offers,key=lambda r:hashlib.sha256(("wide-trap-v1|"+r["game"]["folder"]).encode()).hexdigest())
        selected=[]
        cells=Counter()
        seeds=set()
        for r in ranked:
            i=r["game"]
            if cells[i["cohort"]]<2 and i["seed"] not in seeds:
                selected.append(r);seeds.add(i["seed"]);cells[i["cohort"]]+=1
        for r in ranked:
            if len(selected)>=14:break
            if r["game"]["seed"] not in seeds:
                selected.append(r);seeds.add(r["game"]["seed"])
        save(dest/"selection.json",dict(games=games,offers=offers,selected=selected,statuses=dict(counts)))
        print("Sealed",len(selected),"positions from",len(offers),"offers across",len(games),"games.",flush=True)


if __name__=="__main__":
    main(Path(sys.argv[1]))
