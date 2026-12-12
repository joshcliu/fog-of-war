"""Freeze empirical opponent policies indexed by the opponent's complete private input."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

from benchmarks.overflow_fork.family import referee
from benchmarks.v6_opening_search_memory.private_history_coverage import FROZEN, TRAIN, TEST


def records(cohorts):
    for cohort in cohorts:
        files=sorted(Path(f"results/sketch5-v6-{cohort}-2026-11-21-v1/match").glob("control-*/spec.json"))
        assert len(files)==50
        for file in files:
            spec=json.loads(file.read_bytes())
            side="white" if spec["color"]=="black" else "black"
            seat=int(side=="black")
            argv=json.loads((file.parent/"receipt.json").read_bytes())["commands"][seat]
            assert argv[argv.index("--brain")+1].endswith(FROZEN)
            with gzip.open(file.parent/"replay.json.gz","rt") as stream:
                frames=json.load(stream)["frames"]
            board=referee.FowBoard()
            events=[side]
            for ply,(before,after) in enumerate(zip(frames,frames[1:])):
                if ply>=12:
                    break
                view=before[side]
                assert referee.observation(board,seat==0)==view
                events.append("o:"+view)
                move=after["move"]
                if ply%2==seat:
                    legal=tuple(sorted(m.uci() for m in referee.fow_moves(board)))
                    assert move in legal
                    yield dict(seed=spec["seed"],side=side,turn=ply//2+1,history=tuple(events),legal=legal,move=move)
                    events.append("a:"+move)
                board.push_uci(move)


def best(counts,legal):
    return min(legal,key=lambda m:(-counts.get(m,0),m))


def run(output):
    output.mkdir(exist_ok=False)
    counts=defaultdict(Counter)
    seeds=defaultdict(set)
    menus={}
    priors=defaultdict(Counter)
    train_seeds=set()
    for r in records(TRAIN):
        key=r["history"]
        assert menus.setdefault(key,r["legal"])==r["legal"] and r["seed"] not in seeds[key]
        seeds[key].add(r["seed"])
        train_seeds.add(r["seed"])
        counts[key][r["move"]]+=1
        priors[r["side"],r["turn"]][r["move"]]+=1
    entries=[dict(history=k,legal=menus[k],counts=counts[k]) for k in sorted(counts) if len(seeds[k])>=8]
    book=output/"table.json"
    book.write_text(json.dumps(dict(cohorts=TRAIN,entries=entries),sort_keys=True,separators=(",",":")))
    sha=hashlib.sha256(book.read_bytes()).hexdigest()
    table={tuple(e["history"]):e for e in json.loads(book.read_bytes())["entries"]}
    rows=[]
    bands=defaultdict(Counter)
    groups=defaultdict(Counter)
    for r in records((*TEST,"phase-clock-50","white-opening-replication")):
        assert r["seed"] not in train_seeds
        side,turn=r["side"],r["turn"]
        cohort=bands[f"{side}-{turn}"]
        cohort["decisions"]+=1
        entry=table.get(r["history"])
        if entry:
            assert tuple(entry["legal"])==r["legal"]
            pred=best(entry["counts"],r["legal"])
            prior=best(priors[side,turn],r["legal"])
            stats=dict(matched=1,correct=int(pred==r["move"]),baseline=int(prior==r["move"]))
            cohort.update(stats)
            if 2<=turn<=4:
                groups[side].update(stats)
            rows.append(dict(seed=r["seed"],side=side,turn=turn,move=r["move"],prediction=pred,baseline=prior))
    combined=groups["white"]+groups["black"]
    passed=all(groups[s]["matched"]>=25 and groups[s]["correct"]>=.6*groups[s]["matched"] for s in ("white","black"))
    passed=passed and combined["correct"]-combined["baseline"]>=.1*combined["matched"]
    assert hashlib.sha256(book.read_bytes()).hexdigest()==sha
    result=dict(tableSha256=sha,entries=len(entries),bands=bands,turnsTwoToFour=groups,combined=combined,passed=passed)
    (output/"scores.json").write_text(json.dumps(result,indent=2))
    (output/"predictions.json").write_text(json.dumps(rows,separators=(",",":")))
    print(json.dumps(result))


if __name__=="__main__":
    run(Path(sys.argv[1]))
