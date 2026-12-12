"""Explain actual rescue and harm examples after sealing private predictions."""
from collections import Counter
import json
from pathlib import Path
import sys

import chess
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.private_danger.predict import HISTORY, Sightings, describe, probability
from benchmarks.submission_composition.study import read, save
import math


def cases(out, stage):
    data = read(out/(stage+".json"))
    models=read(out/"model.json")
    results=[]
    for g in data["gameData"]:
        if not g["examples"]:
            continue
        folder = ROOT/"results"/g["study"]/g["id"]/"game"
        frames=read(folder/"replay.json")["frames"]
        rows={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
        for ev in g["examples"]:
            i=ev["ply"]
            side=g["color"]=="white"
            memory=Sightings(side)
            for frame in frames[:i+1]:
                memory.accept(frame[g["color"]])
            moves = [ev["original"],ev["proposal"]]
            features = [describe(memory,m,rows[i]) for m in moves]
            model=models["history"]
            differences={name:model["weights"][j]*(features[1][j]-features[0][j])/model["scale"][j]
                         for j,name in enumerate(model["features"])}
            geometry=[]
            for m,x in zip(moves,features,strict=True):
                n,h=rows[i]["kingGuard"]["counts"][m]
                geometry.append(probability(models["geometry"],x,math.log((h+.5)/(n-h+.5))))
            # The move choices above depend only on the actor's private observations.
            board=FowBoard()
            for frame in frames[1:i+1]:
                board.push_uci(frame["move"])
            assert observation(board,side)==memory.view
            attackers=[]
            for m in moves:
                board.push_uci(m)
                squares=board.attackers(not side,board.king(side))
                attackers.append([dict(square=chess.square_name(s),piece=board.piece_at(s).symbol(),
                    visibleAtDecision=memory.view[s]!="?",lastSeenPly=memory.seen[s],
                    lastSeenPiece=memory.pieces[s]) for s in squares])
                board.pop()
            assert [int(bool(a)) for a in attackers]==ev["observed"]
            results.append(dict(study=g["study"],game=g["id"],side=g["color"],**ev,geometry=geometry,
               originalPiece=board.piece_at(chess.parse_square(moves[0][:2])).symbol(),
               actualAttackers=attackers,contributionsToChangeInLogOdds=sorted(differences.items(),key=lambda k:-abs(k[1]))[:4],
               historyContributions=sorted(((k,v) for k,v in differences.items() if k in HISTORY),key=lambda k:-abs(k[1]))[:3]))
    success=[r for r in results if r["observed"]==[1,0]]
    harm=[r for r in results if r["observed"]==[0,1]]
    summary=dict(rescued=len(success),introduced=len(harm),rescuesReversingRawRisk=sum(r["raw"][1]>r["raw"][0] for r in success),
                 rescuesReversingGeometry=sum(r["geometry"][1]>r["geometry"][0] for r in success))
    save(out/(stage+"-examples.json"),dict(summary=summary,cases=results))
    print(summary)


if __name__=="__main__":
    stage,=sys.argv[1:]
    assert stage in ("diagnostic","prospective")
    with compute_slot("audit private action-risk disagreements "+stage):
        cases(ROOT/"results/private-history-action-danger-v1",stage)
