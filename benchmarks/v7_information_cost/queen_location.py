"""Estimate queen occupancy from the acting seat's remembered sighting on held-out games."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from random import Random
from statistics import mean

from benchmarks.compute_slot import ROOT,compute_slot

DESIGN=Path(__file__).with_name("queen-location-protocol.json")
PLAN=json.loads(DESIGN.read_bytes())
OUT=ROOT/"results"/PLAN["id"]
CACHE=ROOT/"data/public-top30-greek-gift-month-2026-11-21-v1/manifest.json"
FIELD=ROOT/"results/sketch5-v7-compiled-view-field-2026-11-22-v2"


def save(path,obj):
    with path.open("x") as f:
        json.dump(obj,f,sort_keys=True)
        f.write("\n")


def probes(private,white):
    queen="q" if white else "Q"
    pawn="P" if white else "p"
    last=None
    hidden_by=None
    seen_at=0
    emitted=set()
    for ply,view in enumerate(private):
        if view.count(queen)>1:
            last=None
            continue
        if queen in view:
            last=view.index(queen)
            seen_at=ply
            hidden_by=None
            continue
        if last is None or view[last]!="?":
            last=None
            continue
        if hidden_by is None:
            hidden_by="own" if ((ply-1)%2==int(not white)) else "opponent"
        if ply%2!=int(not white):
            continue
        opponent_moves=(ply+int(not white))//2-(seen_at+int(not white))//2
        if not 1<=opponent_moves<=20:
            continue
        bucket=next(i for i,limit in enumerate((2,5,10,20)) if opponent_moves<=limit)
        if (bucket,hidden_by) in emitted:
            continue
        emitted.add((bucket,hidden_by))
        rank,file=divmod(last,8)
        origin_rank=rank-1 if white else rank+1
        ruled_out=(0<=origin_rank<8 and any(0<=f<8 and view[8*origin_rank+f]==pawn for f in (file-1,file+1)))
        yield dict(ply=ply,square=last,age=opponent_moves,bucket=bucket,who=hidden_by,ruledOut=ruled_out)


def decode(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as f:
        return json.load(f)


def paths():
    for rec in json.loads(CACHE.read_bytes())["games"]:
        path=ROOT/rec["path"]
        raw=path.read_bytes()
        assert hashlib.sha256(raw).hexdigest()==rec["sha256"]
        game=json.loads(raw)
        greek="white" if game["white"]=="Greek Gift" else "black"
        assert game[greek]=="Greek Gift" and game["id"]==rec["id"]
        version=game[greek+"Version"]
        if version in (30,33):
            yield "train" if version==30 else "public",greek,game
    for rec in json.loads((FIELD/"match-roster.json").read_bytes()):
        if rec["arm"]=="off":
            game=decode(FIELD/"match"/rec["id"]/"replay.json.gz")
            assert game["id"]==rec["id"]
            yield "field",None,game


def enroll():
    rows=[]
    games=Counter()
    families=defaultdict(set)
    for panel,greek,game in paths():
        frames=game["frames"]
        if len(frames)<=8:continue
        family=tuple(f["move"] for f in frames[1:9])
        families[panel].add(family)
        games[panel]+=1
        for seat in ("white","black"):
            white=seat=="white"
            target="q" if white else "Q"
            part=panel
            if panel=="public":
                part="Greek Gift queen" if greek!=seat else "opposing queen"
            # Oracle square is accessed only after this seat has selected its probes.
            origins=list(probes([f[seat] for f in frames[:-1]],white))
            for row in origins:
                target_present=frames[row["ply"]]["board"][row["square"]]==target
                assert not (row["ruledOut"] and target_present)
                rows.append(dict(**row,game=game["id"],side=seat,family=family,panel=part,y=int(target_present)))
    blocked=families["public"] | families["field"]
    result=[r for r in rows if r["panel"]!="train" or r["family"] not in blocked]
    return result,dict(games),len(families["train"] & blocked)


def fit(rows):
    counts=defaultdict(Counter)
    for r in rows:
        if r["panel"]=="train" and not r["ruledOut"]:
            for key in ((r["bucket"],"all"),(r["bucket"],r["who"])):
                counts[key]["yes"]+=r["y"]
                counts[key]["n"]+=1
    table={}
    for age in range(4):
        a=counts[age,"all"]
        p=(a["yes"]+1)/(a["n"]+2)
        parts={"base":p}
        for event in ("own","opponent"):
            b=counts[age,event]
            parts[event]=(b["yes"]+20*p)/(b["n"]+20)
            parts[event+"Cases"]=b["n"]
        table[str(age)]=parts
    return table


def grade(rows,table):
    games=defaultdict(list)
    panel=Counter()
    for r in rows:
        c=table[str(r["bucket"])]
        a,b=(0.,0.) if r["ruledOut"] else (c["base"],c[r["who"]])
        games[r["family"],r["game"]].append(((a-r["y"])**2,(b-r["y"])**2))
        panel["examples"]+=1;panel["knownEmpty"]+=int(r["ruledOut"])
    clusters=defaultdict(list); totals=[]
    for (opening,_),v in games.items():
        a,b=map(mean,zip(*v))
        totals.append((a,b))
        clusters[opening].append(a-b)
    assert totals
    units=[(sum(vals),len(vals)) for vals in clusters.values()]
    rng=Random(2695226222)
    samples=[]
    for _ in range(2000):
        sample=rng.choices(units,k=len(units))
        samples.append(sum(x for x,n in sample)/sum(n for x,n in sample))
    samples.sort()
    a,b=map(mean,zip(*totals))
    return dict(**panel,games=len(games),families=len(clusters),baseBrier=a,conditionalBrier=b,gain=a-b,
                family95=[samples[49],samples[1949]])


def main():
    with compute_slot(PLAN["id"]):
        OUT.mkdir()
        rows,n,overlap=enroll()
        table=fit(rows)
        save(OUT/"table.json",table)
        result={p:grade([r for r in rows if r["panel"]==p],table) for p in ("Greek Gift queen","opposing queen","field")}
        info=dict(panels=result,sourceGames=n,trainingFamiliesExcluded=overlap,trainingProbes=sum(r["panel"]=="train" for r in rows),
                  passed=all(r["games"]>=40 and r["family95"][0]>0 for r in result.values()),
                  archive=hashlib.sha256(CACHE.read_bytes()).hexdigest(),protocol=hashlib.sha256(DESIGN.read_bytes()).hexdigest(),
                  runner=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        save(OUT/"result.json",info)
        print(json.dumps(info))


if __name__=="__main__":
    main()
