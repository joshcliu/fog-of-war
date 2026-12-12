"""Verify submitted-v6 matches and count sustained material losses following every searched move."""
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
from benchmarks.v6_common_action.material_review import count_material
from benchmarks.v6_entry_chance.review import audit
from benchmarks.v6_opportunity_spread.contracts import verify
from benchmarks.v6_opportunity_spread.study import summarize


def read(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as f:
        return json.load(f)


def survey(folder):
    spec=read(folder/"score.json")
    side=spec["color"]
    seat=side=="white"
    frames=read(folder/"replay.json.gz")["frames"]
    with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:
        trace={r["decision"]:r for r in map(json.loads,f)}
    material=[count_material(frame["board"],seat) for frame in frames]
    totals=Counter()
    examples=[]
    board=referee.FowBoard()
    costs=[]
    for ply,f in enumerate(frames[1:],1):
        action=chess.Move.from_uci(f["move"])
        mine=board.turn==seat
        if mine:
            private=referee.observation(board,seat)
            assert private==frames[ply-1][side]
        board.push(action)
        if not mine:
            continue
        row=trace.get((ply-1)//2+1,{})
        if row.get("decisionSource")!="search":
            continue
        totals["searched"]+=1
        costs.append(row["replySeconds"])
        if ply+1>=len(frames):
            totals["noOpposingReply"]+=1
            continue
        reply=chess.Move.from_uci(frames[ply+1]["move"])
        victim=reply.to_square
        if board.is_en_passant(reply):
            victim+=8 if seat else -8
        if not board.is_capture(reply) or victim!=action.to_square:
            continue
        totals["movedPieceTaken"]+=1
        future=material[ply+1:ply+7]
        if len(future)<6:
            totals["shortAfterCapture"]+=1
        elif max(future)<=material[ply-1]-3:
            totals["sustained"]+=1
            examples.append(dict(ply=ply,action=action.uci(),reply=reply.uci(),capturerVisible=private[reply.from_square]!="?",
                                 materialBefore=material[ply-1],sixPlyBalances=future,bank=row["bank"],
                                 maxPenalty=row.get("maxSpreadPenalty"),leaderChanges=row.get("spreadLeaderChanges")))
    return dict(id=spec["id"],color=side,seed=spec["seed"],points=spec["points"],counts=dict(totals),
                medianSeconds=median(costs) if costs else None,examples=examples)


def review(folder):
    result=audit(folder,"spread",verify,summarize,("spreadPasses","spreadLeaderChanges","maxSpreadPenalty"))
    plan=read(folder/"protocol.json")
    receipt_count=0
    for stage in ("safety","match"):
        for path in (folder/stage).glob("*/receipt.json"):
            receipt,spec=read(path),read(path.parent/"spec.json")
            for side,argv in zip(("white","black"),receipt["commands"],strict=True):
                focal=side==spec["color"]
                enabled=focal and spec["arm"]=="spread"
                assert argv[:2]==["env",f"FOW_OPPORTUNITY_SPREAD={int(enabled)}"]
                for key,value in (("--seed",str(spec[side+"Seed"])),("--rounds","0"),("--role","candidate")):
                    assert argv[argv.index(key)+1]==value
                brain=Path(argv[argv.index("--brain")+1])
                assert str(brain).endswith("/"+(plan["output"]+"/brain" if focal else plan["reserveBrain"]))
                assert str(argv[argv.index("--engine")+1]).endswith("/"+plan["stockfish"])
            receipt_count+=1
    assert receipt_count==108
    for arm in ("control","spread"):
        rows=[survey(p) for p in sorted((folder/"match").glob(arm+"-*"))]
        assert len(rows)==50
        counts=Counter()
        for row in rows:
            counts.update(row["counts"])
        result[arm+"Material"]=dict(games=len(rows),totals=dict(counts),cases=rows,
                                   gamesWithSustainedLoss=sum(bool(r["examples"]) for r in rows))
    return result


if __name__=="__main__":
    result=review(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x") as f:
        print(json.dumps(result,indent=2),file=f)
    print(json.dumps(result["scores"]["match"]))
