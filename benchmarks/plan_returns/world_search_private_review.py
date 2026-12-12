"""A second implementation checks the information available in every simulated reply menu."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import torch
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.submission_composition.study import read, save, sha
from research.apprentice_world_search import WorldSearch


class CheckedSearch(WorldSearch):
    menu_checks=0

    def evaluate(self,queries):
        for history,menu in queries:
            actual=sorted(m.uci() for m in menu)
            replayed=sorted(m.uci() for m in history.tracker.legal_moves())
            if replayed!=actual:
                raise ValueError(f"Simulated seat menu disagrees at {history.ply}: {set(replayed)^set(actual)}")
            self.menu_checks+=1
        return super().evaluate(queries)


def origins(sources):
    selected={}
    for g in sources:
        path=ROOT/g["path"];receipt=read(path/"result.json")
        for side in ("white","black"):
            name=side+"-private.json";assert sha(path/name)==receipt["files"][name]
            priv=read(path/name)
            for k,r in priv["decisions"].items():
                ply=int(k)
                if ply<8 or not r["teacher"]:
                    continue
                window="opening" if ply<32 else "middle" if ply<64 else "late"
                key=g["group"],window
                rank=sha256(f"world-search-private-review-v1/{g['id']}/{side}/{ply}".encode()).hexdigest()
                if key not in selected or rank<selected[key]["rank"]:
                    selected[key]=dict(game=g,rank=rank,side=side,ply=ply,window=window)
    return list(selected.values())


def choose(model,case):
    side,ply=case["side"],case["ply"]; folder=ROOT/case["game"]["path"]
    priv=read(folder/(side+"-private.json"))
    with (folder/side/"private-rpc.jsonl").open() as stream:
        msg=next(v for line in stream if (v:=json.loads(line)["value"]).get("row",{}).get("ply")==ply)
    row=msg["row"];guard=row.get("kingGuard") or {};native=row["move"]
    assert priv["ownMoves"][str(ply)]==native and priv["observations"][ply]==msg["observation"]
    packet=dict(white=side=="white",views=priv["observations"][:ply+1],own={k:v for k,v in priv["ownMoves"].items() if int(k)<ply},
                ply=ply,native=native,source=row["source"],digest=row["digest"],roots=row["roots"],
                counts=guard.get("counts",{}),values=guard.get("values",{}))
    pure=model.choose(dict(packet,source="emergency"))["move"]
    active=(row["source"] in ("search","search_checkpoint") and guard.get("completed") and not guard.get("changed")
            and (guard.get("endpoint"),guard.get("digest"))==(row["endpoint"],row["digest"]))
    if active or (row["source"]=="emergency" and not row.get("error")):
        decision=model.choose(packet)
    else:
        decision=dict(move=native,mode="native")
    return dict(ply=ply,side=side,game=case["game"]["id"],path=case["game"]["path"],window=case["window"],
                view=msg["observation"],native=native,pure=pure,hybrid=decision["move"],mode=decision["mode"])


def main():
    torch.set_num_threads(1)
    out=ROOT/"results/local-world-search-private-review-2026-11-16-v1";out.mkdir(exist_ok=False)
    spec=read(ROOT/"benchmarks/plans/apprentice-world-search-2026-11-16-v1.json")
    path=ROOT/spec["weights"]
    assert sha(path)==spec["sha256"]
    sources=read(ROOT/"results/local-private-search-apprentice-data-2026-11-16-v1/sources.json")["test"]
    cases=origins(sources);save(out/"cases.json",cases)
    search=CheckedSearch(path)
    rows=[]
    for case in cases:
        try:
            rows.append(choose(search,case))
        except Exception as exc:
            save(out/"failure.json",dict(case=case,completed=len(rows),checkedMenus=search.menu_checks,error=repr(exc)))
            raise
    save(out/"sealed-moves.json",rows)
    stats=defaultdict(Counter);evidence=[]
    for r in read(out/"sealed-moves.json"):
        ref=read(ROOT/r["path"]/"referee.json")
        board=FowBoard()
        for uci in ref["moves"][:r["ply"]]:
            board.push_uci(uci)
        assert observation(board,board.turn)==r["view"]
        moves=[chess.Move.from_uci(r[k]) for k in ("native","pure","hybrid")]
        losses=targets(board,moves).astype(int)
        for w in ("all",r["window"]):
            s=stats[w]
            s["positions"]+=1;s[r["mode"]]+=1
            s["changedFromNative"]+=r["native"]!=r["hybrid"]
            for name,loss in zip(("nativeExposed","pureExposed","hybridExposed"),losses):
                s[name]+=int(loss)
        evidence.append(dict(game=r["game"],ply=r["ply"],losses=losses.tolist()))
    save(out/"review.json",dict(aggregation=stats,numberOfPrivateMenusChecked=search.menu_checks,
         sealedHash=sha(out/"sealed-moves.json"),trueBoardUsedForSelection=False,actualExposures=evidence))
    print(dict(stats["all"]),"checked menus",search.menu_checks)


if __name__=="__main__":
    with compute_slot("independent hidden-world/private-menu review of frozen hybrid"):
        main()
