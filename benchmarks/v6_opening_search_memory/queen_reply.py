"""Postgame audit of frozen Black replies on an exactly matching private history."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
from benchmarks.v6_opening_search_memory.private_history_coverage import TRAIN, TEST, FROZEN
from benchmarks.overflow_fork.family import referee


def target():
    board=referee.FowBoard()
    views=[referee.observation(board,False)]
    for move in ("c2c4","d7d5","d1a4"):
        board.push_uci(move)
        views.append(referee.observation(board,False))
    replies={}
    for move in referee.fow_moves(board):
        future=board.copy()
        future.push(move)
        replies[move.uci()]=referee.outcome(future,Counter())
    initial=referee.FowBoard()
    initial.push_uci("c2c4")
    known=initial.copy()
    known.push_uci("d7d5")
    expected_view=referee.observation(known,True)
    compatible=[]
    for move in referee.fow_moves(initial):
        after=initial.copy()
        after.push(move)
        if referee.observation(after,True)==expected_view:
            compatible.append(move.uci())
    assert compatible==["d7d5"]
    return views,replies


def sample(cohorts,views,replies):
    cases=[]
    total=0
    for cohort in cohorts:
        fs=sorted(Path(f"results/sketch5-v6-{cohort}-2026-11-21-v1/match").glob("control-*/spec.json"))
        assert len(fs)==50
        for f in fs:
            spec=json.loads(f.read_bytes())
            if spec["color"]!="white":
                continue
            total+=1
            command=json.loads((f.parent/"receipt.json").read_bytes())["commands"][1]
            assert command[command.index("--brain")+1].endswith(FROZEN)
            with gzip.open(f.parent/"replay.json.gz","rt") as stream:
                frames=json.load(stream)["frames"]
            if len(frames)<5 or frames[2]["move"]!="d7d5" or [r["black"] for r in frames[:4]]!=views:
                continue
            b=referee.FowBoard()
            for step in frames[1:4]:
                b.push_uci(step["move"])
            assert {m.uci() for m in referee.fow_moves(b)}==set(replies)
            reply=frames[4]["move"]
            cases.append(dict(game=str(f.parent),seed=spec["seed"],reply=reply,
                              actualWhite=[frames[1]["move"],frames[3]["move"]],
                              exposesKing=replies[reply]==("1-0","King capturable")))
    assert len({r["seed"] for r in cases})==len(cases)
    return dict(total=total,matched=len(cases),wins=sum(r["exposesKing"] for r in cases),
                exactGames=sum(r["actualWhite"]==["c2c4","d1a4"] for r in cases),
                replyCounts=Counter(r["reply"] for r in cases),cases=cases)


def run(output):
    views,replies=target()
    training=sample(TRAIN,views,replies)
    evaluation=sample((*TEST,"phase-clock-50","white-opening-replication"),views,replies)
    assert not {r["seed"] for r in training["cases"]}&{r["seed"] for r in evaluation["cases"]}
    passed=all(s["matched"]>=10 and s["wins"]*4>=s["matched"] for s in (training,evaluation))
    data=dict(passed=passed,blackViews=views,possibleReplies=replies,training=training,evaluation=evaluation)
    with output.open("x") as f: json.dump(data,f,indent=2)
    print(passed,[(s["wins"],s["matched"],s["exactGames"]) for s in (training,evaluation)])


if __name__=="__main__":
    run(Path(sys.argv[1]))
