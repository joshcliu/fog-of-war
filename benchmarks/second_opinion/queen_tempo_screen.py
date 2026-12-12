"""Lock private decisions, then score whether their tactical premise was true on the archived board."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.second_opinion.queen_tempo import propose,analyze,threatens_queen
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.compute_slot import compute_slot
from benchmarks.checkpoint_rollouts.escape_support import exposed
from referee import FowBoard,fow_moves
import chess

def run(plan):
    out=ROOT/plan["output"]
    out.mkdir()
    def verify():
        for path,h in plan["hashes"].items():
            assert sha(ROOT/path)==h,path
    verify()
    cases=[]
    examined=0
    for spec in plan["games"]:
        metrics=ROOT/spec["metrics"]
        assert sha(metrics)==spec["metricsHash"]
        for r in map(json.loads,metrics.read_text().splitlines()):
            examined+=1
            pick=propose(r)
            if pick:
                cases.append(dict(game=spec["game"],ply=r["ply"],**pick))
                break
    save(out/"private-decisions.json",cases)
    specs={s["game"]:s for s in plan["games"]}
    labels=[]
    for case in cases:
        spec=specs[case["game"]]
        path=ROOT/spec["replay"]
        assert sha(path)==spec["replayHash"]
        board=FowBoard()
        for frame in read(path)["frames"][1:case["ply"]+1]:
            board.push_uci(frame["move"])
        a,b=case["primary"],case["move"]
        legal={m.uci() for m in fow_moves(board)}
        assert {a,b}.issubset(legal)
        labels.append(dict(game=case["game"],ply=case["ply"],primary=a,proposed=b,
                           genuine=analyze(board,chess.Move.from_uci(b)) and not threatens_queen(board,chess.Move.from_uci(a)),
                           primaryExposed=exposed(board,a),alternativeExposed=exposed(board,b)))
    families={r["game"].rsplit("-",1)[0] for r in labels}
    genuine=sum(r["genuine"] for r in labels)
    exposed_count=sum(not r["primaryExposed"] and r["alternativeExposed"] for r in labels)
    save(out/"audit.json",dict(games=len(specs),searchedTurns=examined,activations=len(labels),families=len(families),
         premiseTrue=genuine,newKingExposures=exposed_count,labels=labels,
         passed=len(families)>=8 and genuine>=.8*len(labels) and exposed_count==0))
    verify()
if __name__=="__main__":
    with compute_slot("audit defended pawn threats on historical private searches"):
        run(read(sys.argv[1]))
