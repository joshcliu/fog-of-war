"""Audit the whole-game scores, actual use of the extra second and conditional coverage."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean, median

ROOT=Path(__file__).resolve().parents[2]
PARENT=ROOT/"results/sketch5-v7-origin-search-300-2026-11-23-v1"
DEST=ROOT/"results/local-v7-origin-search-review-2026-11-23-v1.json"


def summarize(path):
    protocol=json.loads((path/"protocol.json").read_bytes())
    official=json.loads((path/"result.json").read_bytes())
    assert official["games"]==300
    costs=defaultdict(lambda:defaultdict(list))
    usage=defaultdict(Counter)
    by_color=defaultdict(Counter)
    first=defaultdict(dict)
    examples={}
    frozen_first={}
    first_costs=defaultdict(dict)
    for item in sorted((path/"match").glob("*/audited.json")):
        row=json.loads(item.read_bytes())
        mode=row["originMethod"]
        seat=row["color"]
        with gzip.open(item.parent/"replay.json.gz","rt") as f:
            replay=json.load(f)
        frames=replay["frames"]
        assert [x["move"] for x in frames[1:5]]==row["opening"]
        outcome=replay["result"]
        score=.5 if outcome=="1/2-1/2" else float((outcome=="1-0")==(seat=="white"))
        assert score==row["points"]
        by_color[mode][seat]+=score
        if mode=="ordinary":
            other="black" if seat=="white" else "white"
            with gzip.open(item.parent/(other+".jsonl.gz"),"rt") as f:
                for frozen in map(json.loads,f):
                    if frozen["decision"]!=3 or frozen["decisionSource"]!="search":
                        continue
                    ply=4+int(other=="black")
                    key=(row["seed"],other,tuple(fr[other] for fr in frames[:ply+1]))
                    frozen_first[key]=frozen["beliefSeconds"]
        with gzip.open(item.parent/(seat+".jsonl.gz"),"rt") as f:
            for t in map(json.loads,f):
                if t["decisionSource"]!="search":
                    continue
                ply=2*(t["decision"]-1)+int(seat=="black")
                assert t["move"]==frames[ply+1]["move"]
                u=usage[mode]
                u["searches"]+=1
                for k in ("searchSeconds","beliefSeconds","constructionSeconds","growthGrant","iterations","expansions"):
                    costs[mode][k].append(t[k])
                if t["freshWorlds"]==128:
                    costs[mode]["chosenReplyRootsOn128"].append(t["freshRootsWithChosenReply"])
                if t["decision"]==3:
                    views=tuple(fr[seat] for fr in frames[:ply+1])
                    key=(row["seed"],seat,views)
                    first[key][mode]=t["move"]
                    first_costs[mode][key]=(t["beliefSeconds"],t["growthGrant"])
                if not t["originConflict"]:
                    continue
                u["conflicts"]+=1
                u["withNewAnswersBoth"]+=min(t["freshOriginAnswers"],t["carryOriginAnswers"])>0
                u["verifiedBoth"]+=min(t["freshOriginVerified"],t["carryOriginVerified"])>0
                u["changedLeader"]+=t["originPolicyLeader"]!=t["move"]
                u["finalFresh"]+=t["freshOriginMove"]==t["move"]
                u["finalCarry"]+=t["carryOriginMove"]==t["move"]
                u["leaderOutsidePair"]+=t["originPolicyLeader"] not in (t["freshOriginMove"],t["carryOriginMove"])
                for k in ("freshOriginGap","carryOriginGap","freshOriginVerified","carryOriginVerified","originSeconds"):
                    costs[mode][k].append(t[k])
                if row["points"] not in examples and t["originPolicyLeader"]!=t["move"] and min(t["freshOriginVerified"],t["carryOriginVerified"])>0:
                    examples[row["points"]]=dict(game=row["id"],ply=ply,side=seat,
                        before=t["originPolicyLeader"],final=t["move"],fresh=t["freshOriginMove"],carried=t["carryOriginMove"])
    same=[v for v in first.values() if len(v)==3]
    for mode,arm in official["arms"].items():
        assert sum(by_color[mode].values())==arm["points"] and usage[mode]["searches"]==arm["usage"]["searches"]
    matched_timing={}
    for mode,entries in first_costs.items():
        diffs=[(frozen_first[k]-v[0],v[1]) for k,v in entries.items() if k in frozen_first]
        if diffs:
            matched_timing[mode]=dict(count=len(diffs),medianSavedBeliefSeconds=median(x for x,_ in diffs),
                medianGrantedSeconds=median(g for _,g in diffs),medianFrozenBeliefSeconds=median(frozen_first[k] for k in entries if k in frozen_first))
    return dict(firstFreeMatchedFrozenTiming=matched_timing,planSha256=hashlib.sha256((path/"protocol.json").read_bytes()).hexdigest(),
                byColor=by_color,usage=usage,examples=examples,
                means={m:{k:mean(v) for k,v in series.items()} for m,series in costs.items()},
                medians={m:{k:median(v) for k,v in series.items()} for m,series in costs.items()},
                firstFreeSamePrivateHistory=dict(count=len(same),originAndJointDiffer=sum(r["origin"]!=r["joint"] for r in same),
                    ordinaryAndJointDiffer=sum(r["ordinary"]!=r["joint"] for r in same)))


if __name__=="__main__":
    result=summarize(PARENT)
    if DEST.exists():
        assert json.loads(DEST.read_text())==json.loads(json.dumps(result))
    else:
        with DEST.open("x") as f:
            json.dump(result,f,indent=2)
            f.write("\n")
    print(json.dumps(result,indent=2))
