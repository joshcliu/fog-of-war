"""Verify Linux match results and independently reconstruct the book's commitments."""
import gzip
import hashlib
import json
import random
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_population import review as population
from benchmarks.rc1_repertoire import games
from benchmarks.paper_clock.study import save, sha


def expected_command(plan,role,seed,log):
    cmd=games.command(plan,role,seed,log)
    if role=="book":
        cmd[2]=str(ROOT/plan["python"])
    return cmd


def audit_book(d,plan):
    row=population.read(d/"game.json")
    with gzip.open(d/"replay.json.gz","rt") as f: frames=json.load(f)["frames"]
    with gzip.open(d/"black.jsonl.gz","rt") as f: traces=list(map(json.loads,f))
    book=population.read(ROOT/plan["book"])
    rng=random.Random(f"rc1-leader-black/{row['seed']}")
    history=[]
    changes=hits=0
    for j in range(min(len(traces),4,(len(frames)-1)//2)):
        t=traces[j]
        ply=2*j+1
        private=[s["black"] for s in frames[:ply+1]]
        key=hashlib.sha256("|".join(["black",*private,*history]).encode("ascii")).hexdigest()
        assert t["bookKey"]==key and not t["bookInvalid"] and t["bookHit"]==(key in book)
        native=t["bookNative"]
        chosen=native
        if key in book and t["decisionSource"] in ("search","repertoire"):
            mass=book[key]
            x=rng.random()*sum(mass.values())
            summed=0.
            for move,w in mass.items():
                summed+=w
                if summed>x:
                    chosen=move
                    break
        assert t["move"]==chosen==frames[ply+1]["move"] and t["bookChanged"]==(chosen!=native)
        assert (t["decisionSource"]=="repertoire")==(chosen!=native)
        hits+=int(key in book);changes+=int(chosen!=native)
        history.append(chosen)
    assert (changes,hits)==(row["bookChanges"],row["bookHits"])
    assert all("bookKey" not in t for t in traces[4:])
    return changes,hits


def audit(out,stage):
    plan=population.read(out/"protocol.json")
    assert plan==population.read(ROOT/"benchmarks/plans"/(out.name+".json"))
    assert all(sha(ROOT/name)==h for name,h in plan["hashes"].items())
    with TemporaryDirectory() as tmp:
        temp=Path(tmp)
        games.prepare(temp)
        for f in ("player.py","repertoire_runtime.py"):
            assert (temp/f).read_bytes()==(out/f).read_bytes()
    lanes={tuple(a) for a in population.read(out/"allocation.json")["lanes"]}
    assert all(len(a)==4 for a in lanes) and len(set().union(*map(set,lanes)))==4*len(lanes)
    rows=[];replays=[]
    for pair in map(json.loads,(out/"completed-pairs.jsonl").open()):
        if pair["games"][0]["stage"]!=stage:continue
        group=[]
        for score in pair["games"]:
            d=out/stage/score["id"]
            assert population.read(d/"game.json")==score
            with patch.object(population,"command",expected_command):
                reviewed=population.audit_game(d,plan,lanes)
            if score["arm"]=="book":audit_book(d,plan)
            replays.append(reviewed)
            group.append(reviewed)
            rows.append(score)
        assert {r["arm"] for r in group}=={"book","reserve"}
        for k in ("opponent","seed","color","lane"):
            assert group[0][k]==group[1][k]
        assert group[0]["color"]=="black"
    expected=96 if stage=="match" else 6
    assert len({r["id"] for r in rows})==len(rows)==expected
    result=games.summarize(rows) if stage=="match" else dict(games=len(rows),forfeits=sum(bool(r["failedSide"]) for r in rows))
    if stage=="match":assert result==population.read(out/"summary.json")
    save(ROOT/"results"/f"local-rc1-black-repertoire-{stage}-review-2026-11-19.json",dict(result=result,replays=replays))
    print(json.dumps(result))


if __name__=="__main__":
    audit(Path(sys.argv[1]).resolve(),sys.argv[2])
