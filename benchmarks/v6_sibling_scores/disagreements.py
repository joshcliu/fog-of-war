"""Replay each strict private-board disagreement with fresh orthodox continuations."""
import json
from pathlib import Path
import sys

import chess
import chess.engine

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_sibling_scores.qualify import LOCAL, REFERENCE, save, sha, utility


def inspect():
    folder=LOCAL/"qualification"
    report=json.loads((folder/"report.json").read_bytes())
    cases=[]
    for case in report["cases"]:
        records=json.loads((folder/(case["id"]+".json")).read_bytes())
        for i,gap in enumerate(case["regrets"]):
            if gap<=0:
                continue
            original=records["off0"][i]
            single=records["on0"][i]
            board=chess.Board(original["fen"])
            choices=[original["best"],single["best"]]
            assert len(set(choices))==2 and single["fen"]==original["fen"]
            assert abs(utility(original["scores"][choices[0]])-utility(original["scores"][choices[1]])-gap)<1e-12
            checks=[]
            for depth in (1,4,8):
                with chess.engine.SimpleEngine.popen_uci(REFERENCE,timeout=20) as engine:
                    engine.configure({"Threads":1,"Hash":16})
                    analysis=engine.analyse(board,chess.engine.Limit(depth=depth),multipv=2,
                                      root_moves=[chess.Move.from_uci(m) for m in choices])
                replies={}
                for row in analysis:
                    line=row["pv"]
                    replies[line[0].uci()]=dict(score=str(row["score"].pov(board.turn)),
                                                 continuation=board.variation_san(line))
                assert set(replies)==set(choices)
                checks.append(dict(depth=depth,replies=replies))
            cases.append(dict(id=case["id"],index=i,fen=board.fen(),stockfish=choices[0],singleton=choices[1],
                              originalScores=[original["scores"][m] for m in choices],
                              singletonScores=[single["scores"][m] for m in choices],checks=checks))
    save(folder/"disagreements.json",dict(report=sha(folder/"report.json"),engine=sha(REFERENCE),cases=cases))
    print(json.dumps(cases))


if __name__=="__main__":
    with compute_slot("Replay both sibling-score disagreements at deeper orthodox depth"):
        inspect()
