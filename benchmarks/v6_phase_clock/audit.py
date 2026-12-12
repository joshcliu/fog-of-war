"""Compute within-game turn spending from the increment-adjusted public clocks."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean, median
import sys

ROOT = Path(__file__).resolve().parents[2]
SIDES=("white","black")
BANDS={"1-5":(1,5), "2-5":(2,5), "6-10":(6,10), "11-15":(11,15), "16-20":(16,20), "21-25":(21,25), "26-30":(26,30)}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def collect(game, side, panel, path):
    assert game["timeControl"]=={"baseSeconds":180.,"incrementSeconds":2.}
    s=SIDES.index(side)
    times, banks=[],[]
    for i in range(s,len(game["frames"])-1,2):
        before,after=game["frames"][i:i+2]
        assert after["ply"]==i+1 and before["ply"]==i
        assert before["clocks"][1-s]==after["clocks"][1-s]
        elapsed=before["clocks"][s]+2.-after["clocks"][s]
        assert elapsed>=-.001, (game["id"],i,elapsed)
        times.append(max(0.,elapsed));banks.append(after["clocks"][s])
    return dict(id=game["id"],side=side,opponent=game[SIDES[1-s]],panel=panel,turns=len(times),
        first=times[0] if times else None,
        bands={name:mean(times[a-1:b]) for name,(a,b) in BANDS.items() if len(times)>=b},
        banks={str(i):banks[i-1] for i in (5,10,15,20,25,30) if len(times)>=i},
        result=game["result"],reason=game["reason"],source=str(path.relative_to(ROOT)))


def describe(rows):
    matched=[r for r in rows if "16-20" in r["bands"]]
    def contrast(rs):
        if not rs:return {"games":0}
        deltas=[r["bands"]["1-5"]-r["bands"]["16-20"] for r in rs]
        return dict(games=len(rs),opening=median(r["bands"]["1-5"] for r in rs),
            late=median(r["bands"]["16-20"] for r in rs),medianEarlyMinusLate=median(deltas),
            openingSlower=sum(d>0 for d in deltas),moveOne=median(r["first"] for r in rs),
            movesTwoToFive=median(r["bands"]["2-5"] for r in rs),bankAfterFive=median(r["banks"]["5"] for r in rs),
            bankAfterTwenty=median(r["banks"]["20"] for r in rs),
            pairedMinusFirst=median(r["bands"]["2-5"]-r["bands"]["16-20"] for r in rs))
    return dict(allGames=len(rows),matched=contrast(matched),
        byColor={side:contrast([r for r in matched if r["side"]==side]) for side in SIDES},
        perBand={b:dict(games=len(vals),median=median(vals)) for b in BANDS
                 if (vals:=[r["bands"][b] for r in rows if b in r["bands"]])})


def run(plan):
    rows=[];seen={};phases=defaultdict(list);slow=Counter()
    def arena(entry):
        file=ROOT/entry["path"]; raw=file.read_bytes();assert digest(raw)==entry["sha256"]
        game=json.loads(raw)
        for side in SIDES:
            key=(game["id"],side)
            name=game[side]+" v"+str(game[side+"Version"])
            if name not in plan["arenaPanels"]:continue
            if key in seen:
                assert seen[key]==game["frames"]
                continue
            seen[key]=game["frames"]
            rows.append(collect(game,side,name,file))
    for file in plan["manifests"]:
        m=json.loads((ROOT/file).read_text());assert m["bothTop20"]
        for e in m["games"]:arena(e)
    for e in sorted((ROOT/plan["prospective"]/"entries").glob("*.json")):
        entry=json.loads(e.read_text());assert all(s["rank"]<=20 for s in entry["seats"])
        arena(entry)
    for directory in sorted((ROOT/plan["linux"]/"match").glob("reserve-*")):
        spec=json.loads((directory/"spec.json").read_text())
        path=directory/"replay.json.gz";side=spec["color"]
        with gzip.open(path,"rt") as f:row=collect(json.load(f),side,"submitted v6 on Sketch5",path)
        with gzip.open(directory/(side+".jsonl.gz"),"rt") as f:logs=[json.loads(l) for l in f]
        rows.append(row)
        if "16-20" in row["bands"]:
            for band,(start,end) in BANDS.items():
                if len(logs)<end:continue
                chunk=logs[start-1:end]
                if not all(r.get("decisionSource")=="search" and all(k in r for k in ("searchSeconds","constructionSeconds","beliefSeconds")) for r in chunk):continue
                phases[band].append({k:mean(r[k] for r in chunk) for k in ("searchSeconds","constructionSeconds","beliefSeconds","positions")})
        for r in logs:
            if r.get("replySeconds",0)<5:continue
            slow["all"]+=1
            if r.get("decisionSource")!="search" or "constructionSeconds" not in r:
                slow["unclassified"]+=1;continue
            parts=dict(belief=r["beliefSeconds"],construction=r["constructionSeconds"],refining=r["searchSeconds"]-r["constructionSeconds"])
            slow[max(parts,key=parts.get)]+=1
    panels={panel:describe([r for r in rows if r["panel"]==panel]) for panel in sorted({r["panel"] for r in rows})}
    return dict(panels=panels,linuxSlowReplyAttribution=slow,orderedLinuxPhases={b:dict(games=len(rs),
        **{k:median(r[k] for r in rs) for k in rs[0]}) for b,rs in phases.items()},games=rows)


if __name__=="__main__":
    path=Path(sys.argv[1]);plan=json.loads(path.read_text())
    with (ROOT/plan["out"]).open("x") as f:
        json.dump(run(plan),f,indent=2);f.write("\n")
