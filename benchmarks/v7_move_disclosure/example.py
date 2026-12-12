"""Illustrate the disclosure score on the first visible-to-quiet archived v7 fork."""
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from benchmarks.compute_slot import compute_slot
from benchmarks.v7_hidden_mobility.endings import ROOT,referee,chess
from benchmarks.v7_move_disclosure.score import Path as WeightedPath,disclosure_value

HERE=Path(__file__).resolve().parent
BASE=ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/sources"


def example(blind=False):
    rows=json.loads((ROOT/"results/local-v7-opponent-quiet-reveal-2026-11-24.json").read_bytes())["cases"]
    case=next(r for r in rows if r["quiet"]==[False,True])
    assert case["game"]=="v7-3198010001-challenger-black"
    game=ROOT/"results/sketch5-v7-hidden-mobility-2026-11-22-v2/match"/case["game"]
    with gzip.open(game/"replay.json.gz") as stream:frames=json.load(stream)["frames"]
    ply=7
    assert frames[ply+1]["move"]==case["moves"][1]
    board=referee.FowBoard();events=[]
    for i,f in enumerate(frames[:ply+1]):
        events.append(f["white"])
        if i<ply:
            action=frames[i+1]["move"]
            if i%2==0:events.append("move "+action)
            board.push(chess.Move.from_uci(action))
    result=[]
    with tempfile.TemporaryDirectory() as tmp:
        binary=Path(tmp)/"probe"
        subprocess.run(["c++","-O3","-std=c++17","-pthread","-I",str(BASE),str(HERE/"defender_probe.cpp"),"-o",str(binary)],check=True)
        for actual,count in zip(case["moves"],case["counts"],strict=True):
            child=board.copy();child.push(chess.Move.from_uci(actual))
            view=referee.observation(child,True)
            raw=subprocess.check_output([binary,"white",ROOT/"reference/assets/stockfish14",*(["blind"] if blind else [])],text=True,
                                        input="\n".join([*events,"fork",view])+"\n",timeout=300)
            header,*lines=raw.splitlines();parents,n=map(int,header.split())
            assert n>=count if blind else n==count
            paths=[]
            for line in lines:
                a,m,*rest=line.split()
                vals={b:float(v) for b,v in zip(rest[::2],rest[1::2],strict=True)}
                paths.append(WeightedPath(a,view,float(m),vals))
            assert len({tuple(sorted(p.replies)) for p in paths})==1
            joint=Counter()
            for p in paths:
                for b,v in p.replies.items():joint[b]+=p.mass*v
            conditioned=next(p for p in paths if p.move==actual)
            norm=sum(p.mass for p in paths)
            result.append(dict(move=actual,parents=parents,distinctBoards=n,possibleMoves=len(paths),
                        conditionalMoveProbability=conditioned.mass/norm,
                        commonReply=max(joint,key=joint.get),toldReply=max(conditioned.replies,key=conditioned.replies.get),
                        score=disclosure_value(paths)[actual]["extraDefenderPoints"],
                        paths=[dict(move=p.move,mass=p.mass,replies=p.replies) for p in paths]))
    return dict(game=case["game"],source="complete defender private prefix, uniform parent and uniform legal moves given parent",
                value="One-reply native depth-one Stockfish/terminal utility rescaled to [0,1]; no continuation game outcomes.",
                cases=result)


def sighting_audit():
    original=json.loads((ROOT/"results/local-v7-disclosure-example-2026-11-24.json").read_bytes())
    masked=example(blind=True)
    result=[]
    for shown,coarse in zip(original["cases"],masked["cases"],strict=True):
        assert shown["move"]==coarse["move"] and shown["parents"]==coarse["parents"]
        before=coarse["commonReply"];after=shown["commonReply"]
        paths=shown["paths"];mass=sum(p["mass"] for p in paths)
        conditional=next(p for p in paths if p["move"]==shown["move"])["replies"]
        result.append(dict(move=shown["move"],menuOnlyBoards=coarse["distinctBoards"],observedBoards=shown["distinctBoards"],
                    menuOnlyReply=before,observedReply=after,
                    valueOfView=sum(p["mass"]*(p["replies"][after]-p["replies"][before]) for p in paths)/mass,
                    valueGivenActualMove=conditional[after]-conditional[before]))
    return dict(game=original["game"],assumptions=original["source"],valueScale=original["value"],cases=result)


if __name__=="__main__":
    with compute_slot("Offline defender disclosure illustration"):
        if sys.argv[1:]==["--sighting"]:
            data=sighting_audit()
            out=ROOT/"results/local-v7-sighting-example-2026-11-24.json"
            with out.open("x") as f:json.dump(data,f,indent=2)
            print(data["cases"])
            sys.exit(0)
        data=example()
        out=ROOT/"results/local-v7-disclosure-example-2026-11-24.json"
        with out.open("x") as f:json.dump(data,f,indent=2)
        for r in data["cases"]:print({k:v for k,v in r.items() if k!="paths"})
