"""Evaluate a version-aware repertoire on untouched v30 Black games."""
from collections import defaultdict
import fcntl
from hashlib import sha256
from pathlib import Path
import random
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import (
    DATA, HERE, OUT, PLAN, OpeningBook, brier, compute_slot, distribution, inventory, read, save, train_book, turns)


def score(g, tables, field, general):
    actors=[OpeningBook(t,"black",0) for t in tables]
    scores=[[],[]]
    covered=[0,0]
    supported_mass=[]
    for views,legal,actual in turns(g,"black"):
        entries=[actor.lookup(views) for actor in actors]
        actor=actors[0]
        key=actor.history.hexdigest()
        assert key==actors[1].history.hexdigest()
        default=field.get(key,{}).get("moves",general[("black",actor.turn)])
        for i,(book,entry) in enumerate(zip(actors,entries,strict=True)):
            if entry:
                assert set(entry["moves"])<=set(legal)
            p=distribution(entry["moves"] if entry else default,legal)
            if actor.turn>1:
                scores[i].append(brier(p,actual))
                covered[i]+=int(bool(entry))
                if entry and i==1:
                    supported_mass.append(p[actual])
            if entry and actual not in entry["moves"]:
                book.active=False
            book.commit(actual)
    # The branch label is available only to the archive analysis.
    white=[f["move"] for f in g["frames"][1:4:2]]
    return dict(id=g["id"],opponent=g["whitePlayerId"],center=white==["e2e4","d2d4"],
                turns=len(scores[0]),oldCovered=covered[0],newCovered=covered[1],mass=supported_mass,
                delta=(statistics.fmean(scores[1])-statistics.fmean(scores[0])) if scores[0] else None)


def summarize(rows):
    by_team=defaultdict(list)
    for row in rows:
        if row["delta"] is not None:
            by_team[row["opponent"]].append(row["delta"])
    turns=sum(r["turns"] for r in rows)
    coverage=sum(r["newCovered"] for r in rows)/turns if turns else 0.
    clusters=list(by_team.values())
    if clusters:
        rng=random.Random(247571)
        sample=sorted(statistics.fmean(x for team in rng.choices(clusters,k=len(clusters)) for x in team)
                      for _ in range(5000))
        interval=[sample[124],sample[4874]]
        mean=statistics.fmean(x for team in clusters for x in team)
    else:
        interval=mean=None
    return dict(games=len(rows),opponents=len(clusters),turns=turns,oldCovered=sum(r["oldCovered"] for r in rows),
        newCovered=sum(r["newCovered"] for r in rows),coverage=coverage,
        actualInNewBook=sum(m>0 for r in rows for m in r["mass"]),
        pairedBrierDifference=mean,opponentBootstrap=interval,
        qualifies=len(rows)>=10 and len(clusters)>=4 and coverage>=.5 and mean<0 and interval[1]<0)


def run():
    dest=OUT/"month"
    dest.mkdir(exist_ok=True)
    manifest=read(DATA/"manifest.json")
    meta={g["id"]:g for g in read(DATA/"selection.json")}
    assert len(manifest["games"])==len(meta)==len({r["id"] for r in manifest["games"]})
    old_train, earlier=inventory()
    excluded={r["id"] for r in read(ROOT/PLAN["historicalPilot"]["archive"])}|set(earlier["black"])|set(earlier["white"])
    recent=[];old=[];test=[]
    for r in manifest["games"]:
        g=meta[r["id"]]
        side="white" if g["white"]=="Greek Gift" else "black"
        version=g[side+"Version"]
        if version==33 or (version==30 and (side!="black" or g["id"] in excluded)):
            continue
        assert sha256((ROOT/r["path"]).read_bytes()).hexdigest()==r["sha256"]
        row=dict(id=g["id"],file=r["path"],side=side)
        if version in (27,28,29): recent.append(row)
        elif version==25: old.append(row)
        elif version==30: test.append(row)
        else: raise ValueError(version)
    recent_table,_=train_book(recent)
    old_table,_=train_book(old)
    merged=old_table|recent_table
    original=read(OUT/"book.json")
    field,general=train_book(old_train,field=True)
    rows=[]
    for r in test:
        g=read(ROOT/r["file"])
        assert g["id"]==r["id"] and g["blackVersion"]==30 and g["black"]=="Greek Gift"
        rows.append(score(g,[original,merged],field,general))
    assert len(rows)==144
    save(dest/"book.json",merged)
    save(dest/"cases.json",rows)
    report=dict(train=dict(recent=len(recent),old=len(old)),recentKeys=len(recent_table),
        supplementaryKeys=len(merged)-len(recent_table),all=summarize(rows),
        center=summarize([r for r in rows if r["center"]]),
        manifest=sha256((DATA/"manifest.json").read_bytes()).hexdigest(),
        protocol=sha256((HERE/"month_book_protocol.json").read_bytes()).hexdigest())
    save(dest/"result.json",report)
    print(report,flush=True)


if __name__=="__main__":
    if not (DATA/"manifest.json").exists():
        with (ROOT/"data/.public-replay-collection.lock").open("r") as f:
            print("Waiting for verified collection",flush=True)
            fcntl.flock(f,fcntl.LOCK_SH)
    if not (DATA/"manifest.json").is_file():
        raise SystemExit("Collection ended without its complete manifest")
    with compute_slot("Test additional archive coverage on held-out Greek Gift central openings"):
        run()
