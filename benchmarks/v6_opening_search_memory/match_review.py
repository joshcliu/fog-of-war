"""Audit branch provenance, private decisions, clocks and terminal points after fetching."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.overflow_fork.family import referee
from benchmarks.v6_opening_search_memory.forks import grade


def review(out):
    rows=list(map(json.loads,(out/"closed.jsonl").read_text().splitlines()))
    config=json.loads((out/"protocol.json").read_text())
    assert {r["spec"]["seed"] for r in rows}==set(range(config["firstSeed"],config["firstSeed"]+50))
    performance=grade(rows)
    result=json.loads((out/"result.json").read_text())
    assert all(result[k]==v for k,v in performance.items())
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    artifacts=json.loads((out/"artifacts.json").read_text())
    lookup=(out/"lookup.txt").read_text().splitlines()
    assert artifacts["brain"]==sha(out/"brain") and artifacts["index"]==sha(out/"lookup.txt")
    assert artifacts["pages"]==[sha(out/row.split()[-1]) for row in lookup]
    assert (out/"protocol.json").read_bytes()==(ROOT/"benchmarks/plans"/(config["id"]+".json")).read_bytes()
    expected_engine=config["remoteHashes"][config["stockfish"]]
    with zipfile.ZipFile(ROOT/"dist/fogitos-deadline-reserve-rc1.zip") as release:
        assert hashlib.sha256(release.read("bin/stockfish14")).hexdigest()==expected_engine
    black_replies=Counter()
    by_view=Counter();accepted=0;times=[];divergences=Counter();examples=[]
    second_decisions={"ordinary":[],"prepared":[]}
    for spec in sorted(rows,key=lambda x:x["spec"]["seed"]):
        d=out/"forks"/str(spec["spec"]["seed"])
        games={}
        for arm in ("prepared","ordinary"):
            with gzip.open(d/(arm+".json.gz"),"rt") as f:
                g=games[arm]=json.load(f)
            audit_frames(dict(frames=g["frames"],**g["outcome"]),800)
            assert g["outcome"]["result"]==spec["outcomes"][arm]["result"]
            assert [r["move"] for r in g["trace"]]==[r["move"] for r in g["frames"][1:]]
        a,b=games["prepared"],games["ordinary"]
        assert a["frames"][:3]==b["frames"][:3]
        assert a["trace"][:2]==b["trace"][:2]
        assert a["trace"][1]["move"]==spec["blackReply"]
        black_replies[spec["blackReply"]]+=1
        assert a["frames"][2]["clocks"]==[round(v,6) for v in spec["commonClocks"]]
        for arm, game in games.items():
            if len(game["trace"])>=3:
                second_decisions[arm].append(game["trace"][2])
        active=bool(spec["usage"]["replyPageNodes"])
        accepted+=active
        if spec["usage"]["replyPageSeconds"] is not None:
            times.append(spec["usage"]["replyPageSeconds"])
        first=next((i for i,(x,y) in enumerate(zip(a["trace"],b["trace"])) if x["move"]!=y["move"]),None)
        divergences["same moves" if first is None else "White second decision" if first==2 else "later"]+=1
        by_view[a["frames"][2]["white"]]+=1
        if a["outcome"]["result"]!=b["outcome"]["result"]:
            examples.append(dict(seed=spec["spec"]["seed"],privateView=a["frames"][2]["white"],
                            actualBlackReply=a["trace"][1]["move"],accepted=active,
                            moves=[x["trace"][2]["move"] for x in (a,b)],firstDifferentPly=first+1 if first is not None else None,
                            outcomes=[x["outcome"] for x in (a,b)]))
    assert accepted==result["admitted"]
    fields=("positions","rootWorlds","offPathWorlds","carriedWorlds","infosets","expansions",
            "iterations","replySeconds","constructionSeconds")
    work={arm:{field:median(values) for field in fields
               if (values:=[r[field] for r in decisions if r.get(field) is not None])}
          for arm,decisions in second_decisions.items()}
    return dict(**performance,admitted=accepted,medianLoad=median(times) if times else None,
                verifiedArtifacts=True,actualBlackReplies=black_replies,
                secondDecisionMedian=work,
                firstDivergence=divergences,privateReplyCounts=by_view,changedOutcomes=examples)


if __name__=="__main__":
    out=Path(sys.argv[1])
    evidence=review(out)
    with (out/"replay-audit.json").open("x") as f:
        json.dump(evidence,f,indent=2)
