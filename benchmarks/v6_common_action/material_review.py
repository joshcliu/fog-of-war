"""Find the first sustained material deficit in the completed matched games."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee

VALUE={"p":1,"n":3,"b":3,"r":5,"q":9,"k":0,"-":0}


def count_material(board, side):
    return sum(VALUE[p.lower()]*(1 if p.isupper()==side else -1) for p in board)


def game_case(folder):
    spec=json.loads((folder/"score.json").read_bytes())
    side=spec["color"]=="white"
    game=json.loads(gzip.decompress((folder/"replay.json.gz").read_bytes()))
    frames=game["frames"]
    values=[count_material(f["board"],side) for f in frames]
    i=next((i for i in range(1,len(frames)-5) if values[i-1]>-3 and max(values[i:i+6])<=-3),None)
    data=dict(id=spec["id"],arm=spec["arm"],side=spec["color"],points=spec["points"],
              lastMaterial=values[-1],firstSustained=None)
    if i is None:
        return data
    before=referee.FowBoard()
    for f in frames[1:i-1]:
        before.push_uci(f["move"])
    if before.turn!=side or i<2:
        # A rare opposing promotion or own unusual transformation can open a deficit.
        data["firstSustained"]=dict(ply=i,privateTurnAvailable=False,balance=values[i])
        return data
    own=chess.Move.from_uci(frames[i-1]["move"])
    reply=chess.Move.from_uci(frames[i]["move"])
    seen=referee.observation(before,side)
    assert seen==frames[i-2][spec["color"]]
    child=before.copy();child.push(own)
    # The opponent can create a promotion deficit even without capturing material.
    square=reply.to_square
    if child.is_en_passant(reply):
        square+=8 if side else -8
    victim=child.piece_at(square)
    captured=child.is_capture(reply)
    trace=list(map(json.loads,gzip.decompress((folder/(spec["color"]+".jsonl.gz")).read_bytes()).splitlines()))
    seq=(i-2)//2+1
    last=next((r for r in trace if r["decision"]==seq),{})
    if last: assert last["move"]==own.uci()
    data["firstSustained"]=dict(ply=i,privateTurnAvailable=True,own=own.uci(),reply=reply.uci(),
                                captured=victim.symbol() if captured else None,
                                movedVictim=captured and own.to_square==square,opponentSourceVisible=seen[reply.from_square]!="?",
                                bank=frames[i-2]["clocks"][int(not side)],materialBefore=values[i-2],balance=values[i],
                                source=last.get("decisionSource"),boards=last.get("positions"))
    return data


def run(base):
    cases=[game_case(p) for p in sorted((base/"match").iterdir()) if p.is_dir()]
    assert len({c["id"] for c in cases})==len(cases)==100
    counts={}
    for arm in ("paired","control"):
        for label,score in (("loss",0),("draw",.5),("win",1)):
            cell=[c for c in cases if c["arm"]==arm and c["points"]==score]
            crossed=[c["firstSustained"] for c in cell if c["firstSustained"]]
            valid=[r for r in crossed if r["privateTurnAvailable"]]
            counts[arm+"-"+label]=dict(games=len(cell),crossed=len(crossed),
                  crossedMedianPly=median(r["ply"] for r in crossed) if crossed else None,
                  medianLastMaterial=median(c["lastMaterial"] for c in cell) if cell else None,
                  documented=len(valid),inSearch=sum(r["source"]=="search" for r in valid),
                  movedOwnVictim=sum(bool(r["movedVictim"]) for r in valid),
                  capturerCurrentlyHidden=sum(not r["opponentSourceVisible"] for r in valid))
    return dict(definition="first transition below or equal to minus 3 that lasts six recorded plies",counts=counts,cases=cases)

if __name__=="__main__":
    r=run(Path(sys.argv[1]))
    with (ROOT/"results/local-v6-common-action-2026-11-21-v1/material-trajectories.json").open("x") as f:
        print(json.dumps(r,indent=2),file=f)
    print(json.dumps(r["counts"]))
