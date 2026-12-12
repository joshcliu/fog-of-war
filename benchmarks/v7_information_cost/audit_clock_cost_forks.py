"""Independently audit the candidate's realized next-turn time and terminal points."""
from collections import Counter, defaultdict
import gzip
from statistics import mean, median

from benchmarks.v7_information_cost import clock_cost_forks as study

base=study.base
OUT=study.OUT


def main():
    with base.compute_slot("Audit clock-cost branch replays"):
        src=base.read(study.study.OUT/"sealed.json")
        ledger={c["id"]:c for c in src["cases"] if c["choice"]!=c["native"]}
        terminal=base.read(OUT/"terminal.json")
        totals=defaultdict(lambda:[0.,0.])
        cases=defaultdict(lambda:[0.,0.])
        times=[]; signs=Counter(); labels={}
        for r in terminal["rows"]:
            spec=ledger[r["id"]]
            srcframes=study.study.frames_of(spec)
            h=spec["ply"];ix=spec["side"]=="black";pair=[]
            candidates=[spec["native"],spec["choice"]]
            rep=(r["seed"]-2695320000)%100
            folder=OUT/"forks"/r["id"]/r["opponent"]/str(rep)
            assert base.read(folder/"pair.json")==r
            for i,action in enumerate(candidates):
                meta=r["arms"][action];file=folder/(action+".json.gz")
                assert base.hash_file(file)==meta["sha256"]
                with gzip.open(file,"rt") as f:
                    import json
                    d=json.load(f)
                assert d["outcome"]==meta["outcome"] and d["frames"][:h+1]==srcframes[:h+1]
                assert d["frames"][h+1]["move"]==action
                assert all(abs(a-b)<1e-5 for a,b in zip(d["frames"][h+1]["clocks"],srcframes[h+1]["clocks"],strict=True))
                study.audit_frames(dict(frames=d["frames"],**d["outcome"]),800)
                points={"0-1":0.,"1-0":1.,"1/2-1/2":.5}[d["outcome"]["result"]]
                focal=1.-points if ix else points
                assert focal==meta["points"]
                totals[r["opponent"]][i]+=focal;cases[r["id"]][i]+=focal
                nextmove=d["trace"][h+2:h+3]
                secs=nextmove[0].get("beliefSeconds") if nextmove else None
                assert secs==meta["nextUpdate"]
                pair.append(secs)
                if r["opponent"]=="starter":
                    foe=d["trace"][h+1::2]
                    assert all(t["decisionSource"]=="capture-first" for t in foe)
                labels[r["id"]]=dict(side=spec["side"],ply=h,ordinary=candidates[0],alternative=candidates[1])
            if all(t is not None for t in pair):
                times.append(pair);signs["quicker" if pair[1]<pair[0] else "slowerOrEqual"]+=1
        assert len(terminal["rows"])==24 and dict(totals)==terminal["ordinaryThenChanged"]
        results=dict(replays=48,byOpponent=totals,byPosition=cases,labels=labels,
            completeNextUpdatePairs=len(times),timeDirection=signs,
            medianNextBeliefSeconds=[median(x[i] for x in times) for i in range(2)] if times else [],
            meanSecondsSaved=mean(a-b for a,b in times) if times else None,
            medianPairedSecondsSaved=median(a-b for a,b in times) if times else None,
            source=base.hash_file(OUT/"terminal.json"))
        base.save(OUT/"replay-audit.json",results)
        print(results,flush=True)


if __name__=="__main__":main()
