"""Retrospective check of whether our invisible alternative actually enlarged the defender's pool."""
from collections import defaultdict
import gzip
import json
from statistics import median

from benchmarks.v7_hidden_mobility.endings import ROOT, referee, chess

PAIRS = [
    ("hidden-mobility", "sketch5-v7-hidden-mobility-2026-11-22-v2"),
    ("pressure-gate", "sketch5-v7-pressure-gate-2026-11-22-v1"),
]


def survey():
    rows, censored = [], []
    for tag, base in PAIRS:
        paired = json.loads((ROOT/"results"/f"local-v7-{tag}-paired-views.json").read_bytes())
        for r in paired["games"]:
            if r["status"] != "switch":
                continue
            if not isinstance(r["receiver"], list) or min(r["receiver"][1:]) <= 0:
                censored.append(r["game"])
                continue
            seat = r["game"].split("-")[-1]
            other = "white" if seat=="black" else "black"
            ply = 2*(r["turn"]-1) + int(seat=="black")
            with gzip.open(ROOT/"results"/base/"match"/r["game"]/"replay.json.gz") as handle:
                frames=json.load(handle)["frames"]
            board=referee.FowBoard()
            for f in frames[1:ply+1]:
                board.push(chess.Move.from_uci(f["move"]))
            assert board.turn == (seat=="white") and frames[ply+1]["move"] == r["actions"][1]
            old_view=referee.observation(board,other=="white")
            assert old_view==frames[ply][other]
            views=[]
            for a in r["actions"]:
                m=chess.Move.from_uci(a)
                assert m in referee.fow_moves(board)
                board.push(m)
                views.append(referee.observation(board,other=="white"))
                board.pop()
            assert views[1]==frames[ply+1][other]
            n0,n1=r["receiver"][1:]
            assert n0>0 and n1>0
            quiet=[v==old_view for v in views]
            rows.append(dict(game=r["game"], moves=r["actions"], quiet=quiet, counts=[n0,n1], sameView=views[0]==views[1]))
    groups=defaultdict(list)
    for row in rows:
        groups[str(row["quiet"])].append(row["counts"][1]/row["counts"][0])
    return dict(cases=rows,censored=censored,summary={k:dict(n=len(v),medianPoolRatio=median(v),
                larger=sum(x>1 for x in v),smaller=sum(x<1 for x in v)) for k,v in sorted(groups.items())})


if __name__=="__main__":
    print(json.dumps(survey(),indent=2))
