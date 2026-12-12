"""Read completed referee clocks and private search traces from the eight-turn study."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import statistics
import sys

JOB = "sketch5-v8-uncapped-opening-eight-2026-11-26-v1"


def distribution(x):
    if not x:
        return None
    ordered = sorted(x)
    return dict(n=len(x), median=statistics.median(x), p90=ordered[(9*len(x)-1)//10], maximum=ordered[-1])


def review(root):
    folder = root/"results"/JOB
    report = {}
    sequences = {}
    for phase in ("coverage","matched"):
        by_turn = defaultdict(lambda: defaultdict(list))
        trouble = Counter()
        games = 0
        for line in (folder/(phase+"-closed.jsonl")).open():
            item = json.loads(line)
            assert item["ok"]
            row = item["row"]
            d = folder/phase/row["id"]
            seat = int(row["color"]=="black")
            with gzip.open(d/"replay.json.gz","rt") as f:
                frames = json.load(f)["frames"]
            with gzip.open(d/(row["color"]+".jsonl.gz"),"rt") as f:
                turns = {t["decision"]:t for t in map(json.loads,f)}
            moves = [t["move"] for t in frames[1:]]
            key = (row["seed"],row["color"])
            sequences.setdefault(key,{})[phase] = (moves,len(row["opening"]),seat)
            games += 1
            banks = []
            for n in range(1,1+len(turns)):
                ply = 2*n-1+seat
                if ply >= len(frames) or ply <= len(row["opening"]):
                    continue
                t = turns[n]
                assert t["move"]==moves[ply-1]
                b = by_turn[n]
                before, after = frames[ply-1]["clocks"][seat], frames[ply]["clocks"][seat]
                b["charge"].append(before+2-after)
                b["bank"].append(after)
                banks.append(after)
                b["fallback"].append(t["decisionSource"]!="search")
                if t["decisionSource"]=="search":
                    for name in ("positions","censusCovered","freshWorlds","iterations"):
                        if name in t: b[name].append(t[name])
                if ply+2<len(frames) and n<=8:
                    reply = moves[ply]
                    ret = turns.get(n+1,{})
                    b["actualReplyDeep"].append(t["decisionSource"]=="search" and reply in ret.get("priorDeepReplyMoves","").split() and ret.get("decisionSource")=="search")
            for threshold in (30,10,5):
                if banks and min(banks)<threshold:
                    trouble[f"under{threshold}Games"]+=1
                    trouble[f"under{threshold}Points"]+=row["points"]
        assert games==200
        report[phase]=dict(games=games,lowBank=dict(trouble),turns={
            n:{k:(dict(count=sum(v),n=len(v)) if k in ("actualReplyDeep","fallback") else distribution(v))
               for k,v in b.items()} for n,b in by_turn.items() if n<=20})
    # Compare actual choices only while the referee move prefix in both runs still agrees.
    shared = Counter()
    for a in sequences.values():
        x,prefix,seat = a["coverage"]
        y,prefix2,seat2 = a["matched"]
        assert (prefix,seat)==(prefix2,seat2) and x[:prefix]==y[:prefix]
        for i,(m,k) in enumerate(zip(x,y)):
            if i>=prefix and i%2==seat and i//2<8:
                shared["choices"]+=1
                shared["different"]+=m!=k
            if m!=k:break
    return dict(source=JOB, arms=report, matchedOpeningChoices=dict(shared))


if __name__=="__main__":
    print(json.dumps(review(Path(sys.argv[1]))))
