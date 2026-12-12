"""Post-selection analysis of the recorded swing and what the bot could have seen beforehand."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import material
from benchmarks.submission_composition.study import read,save,sha
from research.private_material_exchange import action_value, material_delta, tactical, terminal


def analyze(design):
    origin=ROOT/design["origin"]
    discovery=ROOT/design["discovery"]
    sealed=read(discovery/"screened.json")
    deficits={g["id"]:g for g in read(origin/"direct-material-review.json")["games"]}
    report=[]
    for case in sealed:
        if case["cohort"]!="development": continue
        folder=ROOT/case["folder"]
        game=deficits[folder.parent.name]
        pre=game["durableDeficitPly"]
        side=case["color"]=="white"
        frames=read(folder/"replay.json")["frames"]
        rows=list(map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()))
        row=max((x for x in rows if x["ply"]<pre),key=lambda x:x["ply"])
        k=row["ply"]
        board=FowBoard()
        for f in frames[1:k+1]:board.push_uci(f["move"])
        assert row["move"]==frames[k+1]["move"] and observation(board,side)==frames[k][case["color"]] and k+2==pre
        ours,reply=(chess.Move.from_uci(x["move"]) for x in frames[k+1:k+3])
        start=material(board,side)
        facts=board.copy(stack=False)
        delta=material_delta(facts,ours,side)
        facts.push(ours)
        theirs=material_delta(facts,reply,side)
        captor=facts.piece_at(reply.from_square).symbol()
        seen=frames[k+1][case["color"]][reply.from_square] == captor
        offered=max((material_delta(facts,m,not side) for m in tactical(facts)),default=0)
        roots=row["roots"]
        matches=0
        valid=0
        gains=[]
        for fen in roots:
            world=FowBoard(fen)
            if ours not in fow_moves(world):continue
            world.push(ours)
            valid+=1
            if (reply in fow_moves(world) and world.piece_at(reply.from_square)==facts.piece_at(reply.from_square)
                    and world.piece_at(reply.to_square)==facts.piece_at(reply.to_square)):
                matches+=1
            gains.append(max((material_delta(world,m,not side) for m in tactical(world)),default=0))
        truth_values={m.uci():action_value({board.fen(en_passant="fen"):1},side,m) for m in fow_moves(board)}
        played=row["move"]
        menu=case["last"]["values"]
        next_material=[]
        next_board=board.copy(stack=False)
        for f in frames[k+1:k+7]:
            next_board.push_uci(f["move"])
            next_material.append(material(next_board,side))
        report.append(dict(game=game["id"],ply=k,move=played,reply=reply.uci(),replyPiece=captor,sourceVisibleAfterOwn=seen,
                           startMaterial=start,ownDelta=delta,replyDelta=theirs,nextMaterial=next_material,
                           nativeValue=row["kingGuard"]["values"].get(played),rootCount=valid,rootsWithActualCapture=matches,
                           rootsWithAsLargeImmediateGain=sum(g>=-theirs for g in gains),maxActualReplyGain=offered,
                           trueModelValue=truth_values[played],bestTrueFullMenu=max(truth_values.values()),
                           bestTrueShortlist=max((truth_values[m] for m in menu),default=None),
                           menuSize=len(menu),privateAction=case["last"]["move"],alternativeValues=menu))
    assert len(report)==9
    target=discovery/"development-swing-audit.json"
    record=dict(cases=report,sealedSource=sha(discovery/"screened.json"),
                atLeastOneMatchingWorld=sum(g["rootsWithActualCapture"]>0 for g in report),
                actualPieceSourceWasVisible=sum(g["sourceVisibleAfterOwn"] for g in report),
                trueFullMenuCouldGainPawn=sum(g["bestTrueFullMenu"]-g["trueModelValue"]>=1 for g in report),
                privateAlternativeTriggered=sum(g["move"]!=g["privateAction"] for g in report))
    if target.exists(): assert read(target)==record
    else:save(target,record)
    print({k:v for k,v in record.items() if k not in ("cases","sealedSource")})


if __name__=="__main__":
    with compute_slot("inspect sealed development exchanges in the replay"):
        analyze(read(Path(sys.argv[1])))
