"""Audit White's private view and all immediate escapes at each lost opening-study endpoint."""
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median
from benchmarks.greek_gift_model.d4_knight_study import matches
from benchmarks.greek_gift_model.qualify_opening import HERE, OUT, ROOT, compute_slot, read, save

ref=matches.referee


def review(game, trace):
    frames=game["frames"]
    b=ref.FowBoard()
    for frame in frames[1:-1]:
        b.push_uci(frame["move"])
    assert b.turn and frames[-2]["white"] == ref.observation(b,True)
    before=frames[-2]["white"]
    legal=ref.fow_moves(b)
    safe=[]
    for move in legal:
        b.push(move)
        if b.king(False) is None or not b.is_attacked_by(False,b.king(True)):
            safe.append(move.uci())
        b.pop()
    pre_attacked=b.is_attacked_by(False,b.king(True))
    b.push_uci(frames[-1]["move"])
    sources=list(b.attackers(False,b.king(True)))
    assert sources and frames[-1]["move"] not in safe
    return dict(ply=frames[-1]["ply"],move=frames[-1]["move"],alreadyAttacked=pre_attacked,
                hiddenOnly=all(before[s]=="?" for s in sources),escapeCount=len(safe),legalCount=len(legal),
                bank=frames[-2]["clocks"][0],source=trace.get("decisionSource"),positions=trace.get("positions"))


def main():
    name=read(HERE/"d4_knight_protocol.json")["id"]
    d=ROOT/"results"/name
    assert read(d/"result.json")["scores"]["games"] == 96
    records=[]
    for spec in read(d/"match-roster.json"):
        p=d/"match"/spec["id"]
        with gzip.open(p/"replay.json.gz","rt") as f:
            game=json.load(f)
        if game["result"]!="0-1": continue
        assert not game.get("failedSide")
        if game["reason"]!="King capturable": continue
        with gzip.open(p/"white.jsonl.gz","rt") as f:
            trace=[json.loads(line) for line in f]
        last=trace[-1] if len(trace)==(game["frames"][-1]["ply"]+1)//2 else {}
        stats=review(game,last)
        if last: assert last["move"]==stats["move"]
        records.append(dict(id=spec["id"],arm=spec["arm"],opponent=spec["opponent"],**stats))
    summary={}
    for arm in ("knight","native"):
        rs=[r for r in records if r["arm"]==arm]
        summary[arm]=dict(kingLosses=len(rs),possibleEscape=sum(r["escapeCount"]>0 for r in rs),
            hiddenOnly=sum(r["hiddenOnly"] for r in rs),newExposure=sum(not r["alreadyAttacked"] for r in rs),
            source=Counter(r["source"] or "missing" for r in rs),medianBank=median(r["bank"] for r in rs))
    save(OUT/"d4-knight-endings.json",dict(summary=summary,games=records))
    print(summary)


if __name__=="__main__":
    with compute_slot("Review losing private views in the completed paired opening test"):
        main()
