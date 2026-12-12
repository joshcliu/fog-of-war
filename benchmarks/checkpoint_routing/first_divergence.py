"""Find the first actual move difference in the original seed-matched parent tournament."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.checkpoint_routing.qualify_search import seats
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def inspect(key,live,tactical):
    _,side,op=key
    games=[read(f/"replay.json") for f in (live,tactical)]
    frames=[g["frames"] for g in games]
    pair=list(zip(*frames))
    difference=next((i for i,(x,y) in enumerate(pair) if x["move"]!=y["move"]),None)
    if difference is None:
        assert len(frames[0])==len(frames[1])
        return dict(first="identical",side=side,opponent=op)
    ply=difference-1
    for a,b in pair[:difference]:
        assert all(a[k]==b[k] for k in ("ply","move","white","black","board"))
    who=("white","black")[ply%2]
    evidence=dict(first="candidate" if who==side else "opponent",side=side,opponent=op,ply=ply,
                  folders=[str(p.relative_to(ROOT)) for p in (live,tactical)])
    if who==side:
        traces=[]
        for folder,fs in zip((live,tactical),frames,strict=True):
            trace=[json.loads(line) for line in (folder/"candidate.jsonl").read_text().splitlines()]
            row,=[r for r in trace if r["ply"]==ply]
            assert row["move"]==fs[ply+1]["move"]
            traces.append((row,trace))
        (a,_),(b,history)=traces
        evidence.update(moves=[a["move"],b["move"]],view=frames[0][ply][side],source=[a["source"],b["source"]],
                        sameRoots=a["roots"]==b["roots"],sameBeliefDigest=a["digest"]==b["digest"],
                        iterations=[a["iterations"],b["iterations"]],clocks=[a["inputClockSeconds"],b["inputClockSeconds"]],
                        redirected=b["tacticalFrontier"]["replaced"],
                        earlierRedirects=sum(r["tacticalFrontier"]["replaced"] for r in history if r["ply"]<ply))
    return evidence


if __name__=="__main__":
    with compute_slot("audit the first played divergence of the two search checkpoints"):
        live=seats("sketch5-tactical-frontier-matched-parent-2026-11-16-v1","live")
        tactical=seats("sketch5-tactical-frontier-2026-11-16-rc1","frontier")
        assert live.keys()==tactical.keys()
        rows=[inspect(k,folder,tactical[k]) for k,folder in sorted(live.items())]
        own=[r for r in rows if r["first"]=="candidate"]
        out=dict(pairs=len(rows),first=Counter(r["first"] for r in rows),firstCandidateAtPly18OrLater=sum(r["ply"]>=18 for r in own),
                 bothSearching=sum(r["source"]==["search","search"] for r in own),sameSample=sum(r["sameRoots"] for r in own),
                 immediateRedirect=sum(r["redirected"]>0 for r in own),everRedirected=sum(r["redirected"]+r["earlierRedirects"]>0 for r in own),
                 byOpponent={o:Counter(r["first"] for r in rows if r["opponent"]==o) for o in ("frozen","auxiliary","misty-opening")},
                 code=sha(Path(__file__)),rows=rows)
        save(ROOT/"results/checkpoint-first-divergence-2026-11-17.json",out)
        print({k:v for k,v in out.items() if k!="rows"})
