"""Summarize the closed game trajectories and recheck selected turning points."""
from collections import Counter
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from benchmarks.history_frontier.board_evaluation import (
    COHORT, ENGINE, OUT, advance_orthodox, chess, compute_slot, digest, ordered, read, referee, save)


def sustained(vals, minimum):
    return any(all(x is not None and x>=minimum for x in vals[i:i+3]) for i in range(len(vals)-2))


def aggregate(games):
    records=[]
    for g in games:
        own=[r for r in g["trajectory"] if "ourMove" in r]
        mat=[r["material"] for r in own]
        sf=[ordered(r["sf"]) for r in own]
        final=ordered(own[-1]["sfDeep"])
        peak=max((r for r in own if ordered(r["sf"]) is not None),key=lambda r:ordered(r["sf"]))
        high=[i for i,x in enumerate(sf) if x is not None and x>=100]
        records.append({"id":g["id"],"score":g["score"],"finalMaterial":mat[-1],"peakMaterial":max(mat),
                        "terminalMaterial":g["trajectory"][-1]["material"],
                        "sustainedMaterial3":sustained(mat,3),"sustainedSF100":sustained(sf,100),
                        "sustainedSF300":sustained(sf,300),"finalSF":own[-1]["sfDeep"],
                        "finalSF100":final>=100,"finalSFminus100":final<=-100,
                        "peakSF100":bool(high),"selectedPeakDeep100":ordered(peak["sfDeep"])>=100,
                        "turnsAfterLastSF100":len(own)-1-high[-1] if high else None})
    return dict(games=len(games),positiveMaterial=sum(r["finalMaterial"]>0 for r in records),
                equalMaterial=sum(r["finalMaterial"]==0 for r in records),
                positiveTerminalMaterial=sum(r["terminalMaterial"]>0 for r in records),
                negativeMaterial=sum(r["finalMaterial"]<0 for r in records),
                medianFinalMaterial=median(r["finalMaterial"] for r in records),
                everMaterial3=sum(r["peakMaterial"]>=3 for r in records),
                **{k:sum(r[k] for r in records) for k in ("sustainedMaterial3","sustainedSF100","sustainedSF300",
                    "finalSF100","finalSFminus100","peakSF100","selectedPeakDeep100")},perGame=records)


def detail(engine,g,plies):
    fog=referee.FowBoard()
    board=chess.Board()
    out=[]
    for r in g["trajectory"]:
        if r["lastMove"]:
            move=fog.push_uci(r["lastMove"])
            board,_=advance_orthodox(board,fog.fen(en_passant="fen"),move)
        if r["ply"] in plies:
            assert board.is_valid()
            result=engine.analyse(board,chess.engine.Limit(depth=20),game=object())
            side=g["color"]=="white"
            score=result["score"].pov(side)
            played=chess.Move.from_uci(g["trajectory"][r["ply"]+1]["lastMove"])
            out.append(dict(ply=r["ply"],material=r["material"],depth=result["depth"],
                cp=score.score(),mate=score.mate(),toMoveInCheck=board.is_check(),
                orthodoxBest=board.san(result["pv"][0]),played=played.uci(),orthodoxLegal=played in board.legal_moves))
    return out


if __name__=="__main__":
    games=[read(f) for f in sorted(OUT.glob("population-*.json"))]
    reviewed=read(COHORT/"independent-review.json")
    assert len(games)==96 and {g["engineSha"] for g in games}=={digest(ENGINE)}
    for a,expected in reviewed["pointsOutOf24"].items():
        actual=[g for g in games if g["arm"]==a]
        assert len(actual)==24 and sum(g["score"] for g in actual)==expected
    groups={}
    for arm in ["all","both","deep","weight","release"]:
        for label,score in [("wins",1.),("draws",.5),("losses",0.)]:
            groups[arm+"/"+label]=aggregate([g for g in games if (arm=="all" or arm==g["arm"]) and g["score"]==score])
    cases={"population-both-782117101-black":{113},"population-both-782117103-white":{40,76,77,78,79,102},
           "population-both-782117102-white":{6}}
    with compute_slot("recheck selected full-board turning points"):
        with chess.engine.SimpleEngine.popen_uci(str(ENGINE)) as engine:
            engine.configure({"Hash":32,"Threads":1})
            detail_by_game={g["id"]:detail(engine,g,cases[g["id"]]) for g in games if g["id"] in cases}
    save(OUT/"summary.json",dict(method="All nonterminal plies, paired cohort, signed for designated candidate. Depth 12 with cold hash, depth 16 final own decision, four own decisions earlier, and selected peak; depth 20 examples.",
        nonterminalPlies=sum(len(g["trajectory"])-1 for g in games),unscorable=sum("invalidStandardStatus" in r.get("sf",{}) for g in games for r in g["trajectory"]),
        groups=groups,detailedExamples=detail_by_game))
    print(detail_by_game)
