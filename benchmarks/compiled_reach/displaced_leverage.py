"""Bound how many recorded points a policy changing only these decisions could affect."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.compiled_reach.publication_census import exposed
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard,chess,fow_moves,observation

PLAN=ROOT/"benchmarks/plans/sketch5-displaced-policy-returns-2026-11-18-v1.json"


def main():
    plan=read(PLAN)
    ledger=ROOT/plan["discovery"]/"private-selection.json"
    assert sha(ledger)==plan["hashes"][str(ledger.relative_to(ROOT))]
    rows=[];files={}
    for record in read(ledger):
        replay=ROOT/record["folder"]/"replay.json"
        files[str(replay.relative_to(ROOT))]=sha(replay)
        game=read(replay);frames=game["frames"]
        side=record["side"];white=side=="white"
        assert game[side]=="Fogitos Memory Growth 128 RC4"
        points={"1-0":float(white),"0-1":float(not white),"1/2-1/2":.5}[game["result"]]
        checks=[]
        board=FowBoard();at=0
        for event in record["events"]:
            n=event["ply"]
            while at<n:
                board.push_uci(frames[at+1]["move"]);at+=1
            assert board.turn==white and observation(board,white)==frames[n][side]
            a,b=map(chess.Move.from_uci,event["actions"])
            assert a in fow_moves(board) and b in fow_moves(board) and a.uci()==frames[n+1]["move"]
            checks.append(dict(ply=n,switch=event["switch"],before=exposed(board,a),after=exposed(board,b)))
        rows.append(dict(panel=record["panel"],id=record["originGame"],seed=record["originSeed"],side=side,
                         points=points,decisions=sum(1 for j in range(len(frames)-1) if (j%2==0)==white),events=checks))
    panels={}
    for panel in plan["method"]["panels"]:
        group=[r for r in rows if r["panel"]==panel]
        policies={}
        for rule in ("unconditional","conditional"):
            events=[(r,e) for r in group for e in r["events"] if rule=="unconditional" or e["switch"]]
            ids={r["id"] for r,e in events}
            affected=[r for r in group if r["id"] in ids]
            policies[rule]=dict(affectedGames=len(affected),events=len(events),affectedWins=sum(r["points"]==1 for r in affected),
                affectedDraws=sum(r["points"]==.5 for r in affected),affectedLosses=sum(r["points"]==0 for r in affected),
                maxGainPoints=sum(1-r["points"] for r in affected),maxLossPoints=sum(r["points"] for r in affected),
                actualSavedOnePly=sum(e["before"] and not e["after"] for r,e in events),
                actualNewOnePlyLoss=sum(e["after"] and not e["before"] for r,e in events))
        panels[panel]=dict(games=len(group),points=sum(r["points"] for r in group),decisions=sum(r["decisions"] for r in group),policies=policies)
    output=ROOT/"results/local-rc4-displaced-leverage-2026-11-18-v1.json"
    result=dict(panel=panels,rows=rows,selection=sha(ledger),replays=files,
                limits="Ceilings apply to these historical paths for a policy identical until it triggers, under coupled play and unchanged compute/timing before that trigger. Exposed on the factual board is a one-ply counterfactual. Neither constitutes an expected improvement.")
    if output.exists():assert read(output)==result
    else:save(output,result)
    print(panels)


if __name__=="__main__":
    with compute_slot("measure first-intervention opportunity in actual games"):
        main()
