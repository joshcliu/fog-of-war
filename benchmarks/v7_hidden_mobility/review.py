"""Audit terminal games and the distinction between truncation and true exhaustion."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parents[2]
def read(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as f:return json.load(f)

def history():
    base=ROOT/"results/sketch5-v6-tactical-sampler-200-2026-11-21-v1"
    by=defaultdict(list)
    for file in sorted((base/"match").glob("*/score.json")):
        s=read(file)
        g=read(file.parent/"replay.json.gz")
        for name,seat in (("v7",s["color"]),("v6","black" if s["color"]=="white" else "white")):
            path=file.parent/(seat+".jsonl.gz")
            with gzip.open(path,"rt") as f: rows=[json.loads(l) for l in f]
            rows=rows[:len(g["frames"][1+int(seat=="black")::2])]
            first=next((i+1 for i,t in enumerate(rows) if t.get("overflowUpdates",0)>0),None)
            empty=next((i+1 for i,t in enumerate(rows) if t.get("empty") is True),None)
            by[name].append(dict(seed=s["seed"],seat=seat,firstOverflow=first,firstEmpty=empty,
                                 observed=len(rows),plies=len(g["frames"])-1,
                                 failedSearch=sum(r.get("decisionSource")!="search" for r in rows),
                                 points=s["points"] if name=="v7" else 1-s["points"]))
    def aggregate(items):
        return dict(games=len(items),overflow=sum(bool(a["firstOverflow"]) for a in items),
                    empty=sum(bool(a["firstEmpty"]) for a in items),
                    fallbackGames=sum(a["failedSearch"]>0 for a in items),
                    fallbackMoves=sum(a["failedSearch"] for a in items),
                    overflowWithoutRecordedEmpty=sum(bool(a["firstOverflow"]) and not a["firstEmpty"] for a in items),
                    score=sum(a["points"] for a in items))
    report={}
    for n,items in by.items():
        assert len(items)==200
        report[n]=dict(all=aggregate(items),
                       through60Plies=aggregate([a for a in items if a["plies"]<=60]),
                       beyond60Plies=aggregate([a for a in items if a["plies"]>60]))
    path=ROOT/"results/local-v7-mobility-history-2026-11-22.json"
    path.write_text(json.dumps(dict(summary=report,games=by),indent=2)+"\n")
    print(json.dumps(report))
if __name__=="__main__":history()
