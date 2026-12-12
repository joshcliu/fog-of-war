"""Estimate the branching factor at our next actual decision from sealed private positions."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import ctypes as C
from functools import lru_cache
import math
from pathlib import Path
import statistics
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,fow_moves,observation,outcome
from benchmarks.contextual_search.action_labels import SOURCE,PANEL
from benchmarks.contextual_search.check_reply import expected
from benchmarks.contextual_search.kernel import Model
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
OUT=ROOT/"results/local-context-reply-views-2026-11-16-v1"
class Branch(C.Structure):
    _fields_=[("first",C.c_char*65),("second",C.c_char*65),("reply",C.c_char*6),("end",C.c_int),("p",C.c_double)]

@lru_cache(maxsize=1)
def kernel():
    plan=read(ROOT/"benchmarks/plans/contextual-history-and-replies-2026-11-16-v1.json")
    odds,head=read(ROOT/plan["lookup"]),read(ROOT/plan["head"])
    model=Model(OUT/"branch.so",odds,head)
    f=model.lib.reply_views;f.restype=C.c_int
    f.argtypes=[C.c_char_p,C.c_char_p,C.POINTER(C.c_double),C.POINTER(C.c_double),C.POINTER(Branch),C.c_int]
    return model,f,(Branch*512)(),odds,head["weights"]

def oracle(fen,uci):
    _,_,_,odds,head=kernel();b=FowBoard(fen);side=b.turn
    def end():
        z=outcome(b,Counter())
        if not z:return 0
        return 3 if z[0]=="1/2-1/2" else (1 if (z[0]=="1-0")==side else 2)
    if end():return {}
    b.push_uci(uci);first=observation(b,side).encode()
    if end():return {b"":(first,b"",end(),1.)}
    moves=fow_moves(b);keys=[m.from_square+(m.to_square<<6)+((m.promotion or 0)<<12) for m in moves]
    ps=expected(observation(b,b.turn),b.turn,keys,odds,head);paths={}
    for m,p in zip(moves,ps):
        b.push(m);paths[m.uci().encode()]=(first,observation(b,side).encode(),end(),p);b.pop()
    return paths

def worker(spec):
    path=SOURCE/(spec["id"]+".json");r=read(path);assert sha(path)==read(SOURCE/"sealed.json")["hashes"][spec["id"]]
    model,run,buf,_,_=kernel();positions=[]
    for row in r["rows"]:
        support=row["policies"][2]
        if len(support)<32:continue
        paths=0;classes=Counter();terminal=Counter();rejected=0.
        for i,(fen,w) in enumerate(support.items()):
            n=run(fen.encode(),row["own"].encode(),model.logits,model.weights,buf,512)
            assert n>=0
            branches=buf[:n]
            if i==0:
                ref=oracle(fen,row["own"]);assert ref.keys()=={a.reply for a in branches}
                for a in branches:
                    x,y,e,p=ref[a.reply]
                    assert (x,y,e)==(a.first,a.second,a.end) and abs(p-a.p)<1e-11
            if not n:
                rejected+=w;continue
            assert abs(sum(a.p for a in branches)-1)<1e-10
            paths+=n
            for a in branches:
                if a.end:terminal[a.end]+=w*a.p
                else:classes[a.first,a.second]+=w*a.p
        mass=sum(classes.values());assert abs(rejected+sum(terminal.values())+mass-1)<1e-8
        probs=sorted((p/mass for p in classes.values()),reverse=True)
        positions.append(dict(ply=row["ply"],worlds=len(support),paths=paths,classes=len(probs),massLive=mass,
            rejectedSourceMass=rejected,terminal=dict(terminal),effective=(1/sum(p*p for p in probs) if probs else None),
            top32mass=sum(probs[:32]),top8mass=sum(probs[:8]),observations={a.decode()+"|"+b.decode():p for (a,b),p in classes.items()}))
    return dict(id=spec["id"],color=spec["color"],positions=positions)

if __name__=="__main__":
    with compute_slot("measure actual next-decision histories and held-out observation coverage"):
        OUT.mkdir(exist_ok=False);src=Path(__file__).with_suffix(".cpp")
        save(OUT/"design.json",dict(input=sha(SOURCE/"sealed.json"),code=sha(Path(__file__)),nativeCode=sha(src),
            purpose="Exploratory next-decision geometry, after the one-ply study. For the same 173 wider beliefs and each recorded own action, enumerate all legal modeled replies. Sum mass by our two successive private observations, account separately for terminal branches, and keep hidden worlds within each observation. Freeze predictions before reopening actual replay frames. Report predicted live branching and effective count, and how often the next observed live private history was represented. Report unrepresented outcomes at full weight. No repetition history in a root FEN. No outcome or value claim."))
        subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC",src,"-o",OUT/"branch.so"],check=True)
        specs=[g["spec"] for g in read(SOURCE/"positions.json")]
        with ProcessPoolExecutor(max_workers=6) as pool:games=list(pool.map(worker,specs))
        save(OUT/"forecasts.json",games)
        save(OUT/"sealed.json",dict(forecasts=sha(OUT/"forecasts.json"),binary=sha(OUT/"branch.so")))
        n=covered=top8=top32=0
        for g in games:
            frames=read(PANEL/g["id"]/"game/replay.json")["frames"]
            for r in g["positions"]:
                i=r["ply"]
                if i+2>=len(frames)-1:continue
                key=frames[i+1][g["color"]]+"|"+frames[i+2][g["color"]]
                obs=r["observations"];n+=1;covered+=int(key in obs)
                def captured(k):
                    if key not in obs:return 0.
                    threshold=sorted(obs.values(),reverse=True)[min(len(obs),k)-1]
                    if obs[key]>threshold:return 1.
                    if obs[key]<threshold:return 0.
                    return min(1.,(k-sum(v>threshold for v in obs.values()))/sum(v==threshold for v in obs.values()))
                top8+=captured(8);top32+=captured(32)
        rows=[r for g in games for r in g["positions"]];live=[r for r in rows if r["classes"]]
        review=dict(positions=len(rows),withLiveOutcomes=len(live),possiblePaths=sum(r["paths"] for r in rows),
            median={k:statistics.median(r[k] for r in live) for k in ("paths","classes","effective","top8mass","top32mass","massLive")},
            actualNextDecisions=n,actualHistoriesRepresented=covered,actualTop8=top8,actualTop32=top32)
        save(OUT/"review.json",review);print(review,flush=True)

