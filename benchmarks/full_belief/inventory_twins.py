"""Inventory real hidden-history variants for paired action-value training, without outcomes."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import islice
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, observation, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def encode(views, own, menu, side):
    return sha256(json.dumps([side,views,own,menu],separators=(",",":")).encode()).hexdigest()


def prefix_position(prefix,side):
    board=FowBoard()
    views=[observation(board,side)];own=[]
    for row in prefix:
        if board.turn==side:
            own.append(row["move"])
        board.push_uci(row["move"])
        views.append(observation(board,side))
    return board,views,own


def main():
    out=ROOT/"results/local-tactical-twin-inventory-2026-11-18-v1"
    out.mkdir(exist_ok=False)
    # Distinct true placements and complete private histories, indexed before and after the first round.
    roots=defaultdict(lambda:defaultdict(set));children=defaultdict(lambda:defaultdict(dict))
    receipts={};seen_branches=set(); counts=Counter()
    for path in sorted((ROOT/"benchmarks/plans").glob("sketch5-*-2026-11-1*.json")):
        p=read(path)
        if not p.get("jobs") or not p.get("cases") or not p.get("discovery"):continue
        try:
            j=p["jobs"][0];case=p["cases"][str(j["parent"])]
            if not all(k in j for k in ("action","opponent","repeat","index")):continue
            if not all(k in case for k in ("actions","originSeed","side","ply","id")):continue
            folder=ROOT/p["output"]
        except (KeyError,IndexError,TypeError):continue
        if not (folder/"branch-0000"/"moves.jsonl").exists():continue
        cases={};study=path.stem
        for i,c in p["cases"].items():
            pref=ROOT/p["discovery"]/c["id"]/"prefix.json"
            b,vs,own=prefix_position(read(pref),c["side"]=="white")
            assert b.ply()==c["ply"] and b.turn==(c["side"]=="white")
            menu=sorted(m.uci() for m in fow_moves(b))
            root=encode(vs,own,menu,c["side"])
            cases[i]=(b,vs,own,root)
        n=0
        for job in p["jobs"]:
            c=p["cases"][str(job["parent"])]
            game=folder/f"branch-{job['index']:04d}"
            source=game/"moves.jsonl"
            if not source.exists():
                counts["missingMoveFiles"]+=1
                continue
            if source in seen_branches:continue
            seen_branches.add(source)
            with source.open() as stream:
                first=[json.loads(line) for line in islice(stream,3)]
            if not first:
                counts["noFirstMove"]+=1
                continue
            base,vs,own,root=cases[str(job["parent"])]
            side=c["side"]=="white"
            action=first[0]["move"]
            assert action==c["actions"][job["action"]]
            roots[root][base.board_fen()].add(action)
            n+=1
            if len(first)<3:
                counts["endedBeforeNextOwnMove"]+=1
                continue
            board=base.copy(stack=False)
            board.push_uci(action)
            v1=observation(board,side)
            board.push_uci(first[1]["move"])
            menu=sorted(m.uci() for m in fow_moves(board))
            v2=observation(board,side)
            key=encode(vs+[v1,v2],own+[action],menu,c["side"])
            signature=board.board_fen()
            # For a prospective new experiment impose common clocks and duration budget;
            # the index deliberately does not assert equality of original clock features.
            if signature not in children[key]:
                children[key][signature]=dict(source=study,index=job["index"],parent=job["parent"],side=c["side"],
                    ply=c["ply"]+2,seed=c["originSeed"],
                    actualOwnChoice=first[2]["move"],legal=menu,clock=first[1].get("clocks"),
                    prefixSha=sha(ROOT/p["discovery"]/c["id"]/"prefix.json"))
        receipts[study]=dict(protocol=sha(path),nonemptyMoves=n)
    candidate={}
    for key,groups in children.items():
        if len(groups)<2:continue
        legal=next(iter(groups.values()))["legal"]
        assert all(v["legal"]==legal for v in groups.values())
        if len(legal)<2:continue
        candidate[key]=list(groups.values())
    supported_multi=sum(len(states)>=2 and len(set.intersection(*states.values()))>=2 for states in roots.values())
    result=dict(studies=len(receipts),readMoveFiles=len(seen_branches),roots=len(roots),rootGroupsWithDistinctPlacements=sum(
        len(states)>=2 for states in roots.values()),rootGroupsWithTwoCommonPlayedChoices=supported_multi,
        reachedPrivateHistories=len(children),reachedTwins=len(candidate),distinctReachableSeeds=len({
        r["seed"] for cases in candidate.values() for r in cases}),distinctPlayedChoicesAcrossTwins=sum(
        len({r["actualOwnChoice"] for r in v})>=2 for v in candidate.values()),counts=dict(counts),
        code=sha(Path(__file__)),protocols=receipts)
    save(out/"families.json",candidate)
    result["familiesFile"]=sha(out/"families.json")
    save(out/"review.json",result)
    print(json.dumps({k:v for k,v in result.items() if k!="protocols"}))


if __name__=="__main__":
    with compute_slot("inventory private-history twins without loading terminal returns"):main()
