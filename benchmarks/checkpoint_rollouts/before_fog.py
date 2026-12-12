"""Compare moves by the hardest private observation they can leave next turn."""
from collections import defaultdict
import math
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,fow_moves,observation,outcome
from collections import Counter
from benchmarks.checkpoint_rollouts.exact_defense import equilibrium
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.submission_composition.study import read,save
from benchmarks.compute_slot import compute_slot


def safety(board, first):
    b=board.copy(stack=False)
    side=b.turn
    b.push_uci(first)
    def terminal(x):
        end=outcome(x,Counter())
        if end is None:
            return None
        return .5 if end[0]=="1/2-1/2" else float((end[0]=="1-0")==side)
    value=terminal(b)
    if value is not None:
        return dict(lo=value,hi=value,hardestWorlds=1,enemyReplies=0,groups=0)
    groups=defaultdict(list)
    bounds=[]
    menu=fow_moves(b)
    after=observation(b,side)
    for reply in menu:
        b.push(reply)
        value=terminal(b)
        if value is not None:
            bounds.append((value,value,1))
        else:
            moves=tuple(sorted(m.uci() for m in fow_moves(b)))
            obs=observation(b,side)
            groups[after,obs,moves].append(tuple(int(not exposed(b,m)) for m in moves))
        b.pop()
    for cols in groups.values():
        matrix=list(set(zip(*cols,strict=True)))
        if any(all(v) for v in matrix):
            lo=hi=1.
        elif any(not any(v) for v in zip(*matrix,strict=True)):
            lo=hi=0.
        else:
            _,lo,hi=equilibrium(sorted(matrix))
        bounds.append((lo,hi,len(cols)))
    return dict(lo=min(r[0] for r in bounds),hi=min(r[1] for r in bounds),
                hardestWorlds=min(bounds)[2],enemyReplies=len(menu),groups=len(groups))


def main():
    folder=ROOT/"results/sketch5-king-escape-2026-11-14-rc1"
    cache={}
    occurrences=[]
    for d in sorted(folder.glob("population-*/game")):
        game=read(d/"summary.json")
        frames=read(d/"replay.json")["frames"]
        for line in (d/"candidate.jsonl").read_text().splitlines():
            r=json.loads(line)
            if not 1<=r["ply"]<=12 or r.get("source")!="search" or r.get("error"):
                continue
            snap=r.get("snapshot") or {}
            g=r.get("kingGuard") or {}
            if (snap.get("coverage")!="exact" or snap["size"]!=1 or len(set(r["roots"]))!=1 or r["truncated"]
                    or r["droppedContinuations"] or not g.get("completed") or (g["digest"],g["endpoint"])!=(r["digest"],r["endpoint"])
                    or (snap["digest"],snap["endpoint"])!=(r["digest"],r["endpoint"])):
                continue
            original=(r.get("kingEscape") or {}).get("original",r["move"])
            values=g["values"]
            if g["counts"].get(original)!=[1,0] or not math.isfinite(values.get(original,math.nan)):
                continue
            moves=[original]+sorted((m for m,c in g["counts"].items() if m!=original and c==[1,0]
                         and values.get(m,-math.inf)>=values[original]-.08),key=lambda m:(-values[m],m))[:2]
            if len(moves)<2:
                continue
            fen=r["roots"][0]
            b=FowBoard(fen)
            assert observation(b,b.turn)==frames[r["ply"]][game["color"]] and all(m in {x.uci() for x in fow_moves(b)} for m in moves)
            key=(fen,*moves)
            if key not in cache:
                scores=[safety(b,m) for m in moves]
                best=max(range(len(moves)),key=lambda i:scores[i]["lo"])
                change=scores[best]["lo"]-scores[0]["hi"]>=.2
                cache[key]=dict(fen=fen,moves=moves,scores=scores,select=moves[best] if change else original)
            occurrences.append(dict(id=game["id"],ply=r["ply"],key=key))
    save(ROOT/"results/local-escape-before-fog-qualification.json",dict(unique=list(cache.values()),occurrences=occurrences))
    print(json.dumps(dict(eligible=len(occurrences),unique=len(cache),changes=sum(x["select"]!=x["moves"][0] for x in cache.values()),
        changedDecisions=sum(cache[r["key"]]["select"]!=r["key"][1] for r in occurrences))))


if __name__=="__main__":
    with compute_slot("look one move before losing private defensive options"):
        main()
