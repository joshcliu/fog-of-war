"""Condition the Black-turn timing comparison on unchanged vision and own opening moves."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from benchmarks.v7_opening_clocks.predictable_reply import (
    ARCHIVE, OUT, ROOT, TRAIN, compute_slot, decisions, describe, pair, read, save,
)

PROTOCOL = Path(__file__).with_name("unchanged_branch_protocol.json")


def match(rows, level):
    strata = defaultdict(lambda:{"common": [], "rare":[]})
    for row in rows:
        key = (row["turn"],)
        if level in ("ownMoves","sameViewAndOwnMoves"):
            key += (row["ownMoves"],)
        if level=="sameViewAndOwnMoves":
            key += (row["view"],)
        strata[key]["common" if row["earlier"]>=10 else "rare"].append(row)
    paired = [dict(p, parent=" / ".join(map(str,key))) for key, bucket in strata.items() for p in pair(bucket)]
    report = describe(paired)
    report["commonOnlyFast"] = sum(p["common"]["seconds"]<1<=p["rare"]["seconds"] for p in paired)
    report["unseenOnlyFast"] = sum(p["rare"]["seconds"]<1<=p["common"]["seconds"] for p in paired)
    report["distinctOwnSequences"] = len({p["common"]["ownMoves"] for p in paired})
    ids = { (p[t]["game"],p[t]["turn"]) for p in paired for t in ("common","rare")}
    assert len(ids)==2*len(paired)
    return report, paired


def main():
    selection = {r["id"]:r for r in read(ARCHIVE/"selection.json")}
    historical = Counter()
    test = []
    for ref in read(ARCHIVE/"manifest.json")["games"]:
        meta=selection[ref["id"]]
        if meta["black"]!="Greek Gift" or meta["blackVersion"] not in (*TRAIN,30):
            continue
        data=(ROOT/ref["path"]).read_bytes()
        assert sha256(data).hexdigest()==ref["sha256"]
        game=json.loads(data)
        assert game["timeControl"]=={"baseSeconds":180,"incrementSeconds":2}
        assert game["id"]==ref["id"] and game["black"]=="Greek Gift" and game["blackVersion"]==meta["blackVersion"]
        f=game["frames"]
        for parent,view,r in decisions(game,"black"):
            ply = 2*r["turn"]-1
            if r["turn"]<6 or view!=f[ply-1]["black"]:
                continue
            key=parent,view
            if game["blackVersion"] in TRAIN:
                historical[key]+=1
            else:
                test.append(dict(r, parent=parent, view=view, ownMoves=" ".join(f[i]["move"] for i in range(2,ply,2))))
    attrition=Counter()
    rows=[]
    for r in test:
        count=historical[r["parent"],r["view"]]
        level="unseen" if not count else "familiar" if count>=10 else "intermediate"
        attrition[level]+=1
        if level!="intermediate":
            rows.append(dict(r,earlier=count))
    reports, pairs={},{}
    for level in ("ownMoves","sameViewAndOwnMoves","turnOnly"):
        reports[level],pairs[level]=match(rows,level)
    primary=reports["ownMoves"]
    passed=(primary["pairs"]>=20 and primary["distinctOwnSequences"]>=5 and primary["medianSaving"]>=.5
            and primary["commonOnlyFast"]-primary["unseenOnlyFast"]>=.20*primary["pairs"])
    save(OUT/"unchanged-branch-clocks.json",dict(protocolHash=sha256(PROTOCOL.read_bytes()).hexdigest(),
         sourceHash=sha256(Path(__file__).read_bytes()).hexdigest(),archiveHash=sha256((ARCHIVE/"manifest.json").read_bytes()).hexdigest(),
         eligible=attrition,reports=reports,pairs=pairs,investigate=passed))
    print(json.dumps(dict(eligible=attrition,results=reports,investigate=passed),indent=2))


if __name__=="__main__":
    with compute_slot("Hold unchanged vision fixed while comparing public Black reply times"):
        main()
