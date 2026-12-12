"""Score candidate board distributions on authentic V6 opening decisions."""
from collections import Counter, defaultdict
from contextlib import contextmanager
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_opening_posterior.fit import observations

HERE=Path(__file__).parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fit(entries):
    cells=defaultdict(lambda:defaultdict(Counter))
    for entry in entries:
        folder=ROOT/entry["folder"]
        archive=folder/"replay.json.gz"
        receipt=folder/"receipt.json"
        assert digest(archive)==entry["sha"] and digest(receipt)==entry["receipt"]
        seat=entry["seat"]
        i=int(seat=="black")
        argv=json.loads(receipt.read_bytes())["commands"][i]
        assert argv[argv.index("--brain")+1].endswith("/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain")
        assert argv[argv.index("--role")+1]=="candidate" and argv[argv.index("--rounds")+1]=="0"
        frames=json.loads(gzip.decompress(archive.read_bytes()))["frames"]
        board=referee.FowBoard()
        key=seat[0]
        for ply,(frame,after) in enumerate(zip(frames[:6],frames[1:7])):
            view=referee.observation(board,not i)
            assert frame[seat]==view
            key+="|o:"+view
            action=after["move"]
            move=board.parse_uci(action)
            if ply%2==i:
                assert move in referee.fow_moves(board)
                for context in (key,seat[0]+"|v:"+view):
                    cells[context][entry["seed"]][action]+=1
                key+="|a:"+action
            board.push(move)
    policy={}
    for key,seeds in cells.items():
        if len(seeds)<5:
            continue
        weights=Counter()
        for counts in seeds.values():
            for action,count in counts.items():
                weights[action]+=count/(sum(counts.values())*len(seeds))
        policy[key]=weights
    return policy


@contextmanager
def probe(binary,model):
    with subprocess.Popen([binary,model],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as process:
        try:
            yield process
        finally:
            process.stdin.close()
            if process.wait()!=0:
                raise RuntimeError("Native opponent-history probe failed")


def estimate(process,key):
    process.stdin.write(key+"\n")
    process.stdin.flush()
    results=[]
    for _ in range(2):
        n,paths,full,views,seconds=process.stdout.readline().split()
        distribution={}
        for _ in range(int(n)):
            fen,prob=process.stdout.readline().rstrip().split("\t")
            distribution[fen]=float(prob)
        assert len(distribution)==int(n) and abs(sum(distribution.values())-1)<1e-9
        results.append((distribution,dict(paths=int(paths),fullHits=int(full),viewHits=int(views),seconds=float(seconds))))
    return results


def summarize(rows):
    def mean(field):
        return statistics.fmean(r[field] for r in rows) if rows else None
    return dict(decisions=len(rows),distinctKeys=len({r["key"] for r in rows}),
                natsVsUniform=mean("vsUniform"),natsVsDirect=mean("vsDirect"),
                natsVsCurrentView=mean("vsView"),medianMs=1000*statistics.median(r["seconds"] for r in rows) if rows else None,
                maxMs=1000*max((r["seconds"] for r in rows),default=0))


def main(path):
    plan=json.loads(path.read_bytes())
    archive=ROOT/plan["inputs"]
    entries=json.loads(archive.read_bytes())["inputs"]
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        by_panel={panel:[e for e in entries if e["panel"]==panel] for panel in ("fit","development","heldout")}
        seeds=[{e["seed"] for e in rows} for rows in by_panel.values()]
        assert all(s.isdisjoint(t) for i,s in enumerate(seeds) for t in seeds[:i])
        model=out/"policy.tsv"
        with model.open("x") as writer:
            for key,weights in sorted(fit(by_panel["fit"]).items()):
                for action,weight in sorted(weights.items()):
                    print(key,action,format(weight,".15g"),sep="\t",file=writer)
        direct=defaultdict(dict)
        for line in (ROOT/plan["reference"]).read_text().splitlines():
            key,fen,p=line.split("\t")
            direct[key][fen]=float(p)
        binary=out/"probe"
        subprocess.run(["c++","-std=c++17","-O3","-I",ROOT/plan["source"],HERE/"probe.cpp","-o",binary],check=True)
        results={}
        cache={}
        with probe(binary,model) as native,(out/"decisions.jsonl").open("x") as log:
            for panel in ("development","heldout"):
                rows=[]
                for entry in by_panel[panel]:
                    for turn,key,fen,n in observations(entry):
                        if turn>3 or n<=1:
                            continue
                        if key not in cache:
                            cache[key]=estimate(native,key)
                        (last,_),(full,stats)=cache[key]
                        assert len(full)==len(last)==n and fen in full and last.keys()==full.keys(),(entry["folder"],turn,n,len(full))
                        uniform=1/n
                        direct_p=direct[key].get(fen,0.) if key in direct else uniform
                        prob=(uniform+full[fen])/2
                        row=dict(panel=panel,key=key,folder=entry["folder"],seed=entry["seed"],turn=turn,
                                 color=key[0],boards=n,directKey=key in direct,truth=fen,nativeProb=prob,
                                 vsUniform=math.log(prob/uniform),vsView=math.log(2*prob/(uniform+last[fen])),
                                 vsDirect=math.log(2*prob/(uniform+direct_p)),**stats)
                        rows.append(row)
                        print(json.dumps(row),file=log)
                results[panel]=dict(**summarize(rows),unseenDirect=summarize([r for r in rows if not r["directKey"]]),
                                    byColor={c:summarize([r for r in rows if r["color"]==c]) for c in "wb"})
        held=results["heldout"]["unseenDirect"]
        results["qualifies"]=all(results[p]["natsVsDirect"]>0 for p in ("development","heldout")) and held["decisions"]>=20 and held["natsVsUniform"]>0
        results["hashes"]={str(f.relative_to(ROOT)):digest(f) for f in (path,model,archive,ROOT/plan["reference"],ROOT/plan["source"]/"belief.cpp",HERE/"study.py",HERE/"likelihood.hpp",HERE/"probe.cpp",binary)}
        (out/"summary.json").write_text(json.dumps(results,indent=2)+"\n")
        print(json.dumps({k:v for k,v in results.items() if k!="hashes"}))


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())

