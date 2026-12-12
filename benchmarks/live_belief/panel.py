"""Enumerate two-event private histories on the pinned parent sample, and verify the native repair."""
from collections import Counter
from pathlib import Path
from hashlib import sha256
import json
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard, fow_moves, observation, position_key
import chess


def key(b):
    placement,side,rights,ep=position_key(b)
    return (placement,side,rights,-1 if ep is None else ep)


def event(view,prev,side,own):
    pieces="PNBRQKpnbrqk"
    mine="PNBRQK" if side else "pnbrqk"
    missing=[i for i,c in enumerate(prev) if c in mine and view[i] not in mine]
    captured=min(missing,default=-1)
    landing=captured if captured>=0 and view[captured] in pieces and view[captured] not in mine else -1
    m=chess.Move.from_uci(own) if own else None
    return (m is not None,(m.from_square,m.to_square,m.promotion or 0) if m else (0,0,0),
            sum(1<<i for i,c in enumerate(view) if c!="?"),
            [sum(1<<i for i,c in enumerate(view) if c==s) for s in pieces],captured,landing)


def royal_live(b):
    return (b.king(b.turn) is not None and b.king(not b.turn) is not None
            and not b.is_attacked_by(b.turn,b.king(not b.turn)))


def python_layers(roots, side, move, views, live):
    boards={key(b):b for f in roots if (b:=FowBoard(f)) and (not live or royal_live(b))}
    counts=[]
    for depth in range(2):
        nxt={}
        for b in boards.values():
            assert b.turn==(side if depth==0 else not side)
            for m in ([chess.Move.from_uci(move)] if depth==0 else fow_moves(b)):
                x=b.copy(stack=False)
                x.push(m)
                if live and not royal_live(x): continue
                if observation(x,side)==views[depth+1]:
                    nxt[key(x)]=x
        boards=nxt
        counts.append(set(boards))
    return counts


def native_layers(cls,roots,side,move,views,enabled,slices):
    factory_args=(roots,side,262144,379838111)
    b=cls(*factory_args,True) if enabled else cls(*factory_args)
    sets=[]
    for d in range(2):
        b.append(*event(views[d+1],views[d],side,move if d==0 else None))
        while not b.finished(): b.advance(.1,slices)
        assert b.audit_queue() and not b.stats()[4]
        sets.append({key(FowBoard(f)) for f in b.get_by_index(list(range(b.size())))})
    return sets,b.live_exclusions()


def probes(games):
    chosen=[]
    for g in games:
        logs=list(map(json.loads,(g/"candidate.jsonl").read_text().splitlines()))
        eligible=[]
        for i,row in enumerate(logs[:-1]):
            guard=row.get("kingGuard") or {}
            table=guard.get("counts") or {}
            n,k=table.get(row["move"],[0,0])
            if (row["ply"]>=16 and row["roots"] and len(set(row["roots"]))>=2 and
                guard.get("completed") and n==guard["worlds"] and n>0 and logs[i+1]["ply"]==row["ply"]+2):
                tie=sha256(f'{g.parent.name}/{row["ply"]}'.encode()).digest()
                eligible.append((k/n,tie,row))
        if not eligible:continue
        risk,tie,row=max(eligible,key=lambda item:item[:2])
        chosen.append((g,row,risk))
    return chosen


def check(plan, cls):
    p=read(plan)
    for n,h in p["pins"].items(): assert sha(ROOT/n)==h,n
    origin=ROOT/p["origin"]
    games=[origin/s["arm"]/s["id"]/"game" for s in read(origin/"protocol.json")["games"]
           if s["stage"]=="population" and s["arm"]=="combined"]
    cases=probes(games)
    receipts=[]
    totals=Counter()
    for folder,row,risk in cases:
        rp=read(folder/"replay.json")
        spec=read(folder/"spec.json")
        seat=spec["color"]
        side=seat=="white"
        k=row["ply"]
        views=[f[seat] for f in rp["frames"][k:k+3]]
        assert row["move"]==rp["frames"][k+1]["move"]
        roots=sorted(set(row["roots"]))
        for fen in roots:
            b=FowBoard(fen)
            assert observation(b,side)==views[0] and chess.Move.from_uci(row["move"]) in fow_moves(b)
        results={}
        for enabled in [False,True]:
            want=python_layers(roots,side,row["move"],views,enabled)
            got,counts=native_layers(cls,roots,side,row["move"],views,enabled,4096)
            micro,mcounts=native_layers(cls,roots,side,row["move"],views,enabled,1)
            assert got==micro==want and counts==mcounts,(spec["id"],k,enabled,[len(a^b) for a,b in zip(got,want)])
            results[enabled]=got
            if enabled: totals.update(excludedOwn=counts[0],excludedOpponent=counts[1])
            else: assert not any(counts)
        old,new=results[False],results[True]
        assert all(x<=y for x,y in zip(new,old))
        # Referee truth is used now to verify that replaying the factual path remains possible.
        truth=FowBoard()
        for f in rp["frames"][1:k+1]:truth.push_uci(f["move"])
        factual,_=native_layers(cls,[truth.fen(en_passant="fen")],side,row["move"],views,True,4096)
        for j,f in enumerate(rp["frames"][k+1:k+3]):
            truth.push_uci(f["move"])
            assert key(truth) in factual[j],(spec["id"],k,j)
        delta=len(old[1]-new[1])
        totals.update(cases=1,removedCurrent=len(old[0]-new[0]),removedNext=delta,
                      wrongPathsAffectNext=int(delta>0),newlyEmpty=int(bool(old[1]) and not new[1]))
        receipts.append(dict(id=spec["id"],color=seat,opponent=spec["opponent"],ply=k,
                             privateGuardRisk=risk,rootCount=len(roots),move=row["move"],
                             old=[len(s) for s in old],live=[len(s) for s in new],removedAtNext=delta))
    affected={(c["opponent"],c["id"].rsplit("-",2)[1]) for c in receipts if c["removedAtNext"]}
    qualified=(len(affected)>=4 and len({x[0] for x in affected})>=2 and len(cases)>=48)
    return dict(passed=qualified,cases=receipts,totals=totals,independentAffected=len(affected),
                nativeMatchesIndependentOracle=True,allFactualPathsSurvived=True,
                sample="One private-risk-selected turn per eligible game. Frequency is enriched for risk.")


if __name__=="__main__":
    plan=Path(sys.argv[1]);native=Path(sys.argv[2]);out=Path(sys.argv[3])
    sys.path.insert(0,str(native.resolve()))
    from fow_rust import BoundedBelief
    with compute_slot("private live-belief replay audit"):
        result=check(plan,BoundedBelief)
        save(out,result)
        print(result["passed"],result["totals"],result["independentAffected"])
