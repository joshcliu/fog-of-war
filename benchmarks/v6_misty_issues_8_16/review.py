"""Independently regrade the 150 normal-clock replays and match their move receipts."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import sha
from benchmarks.v6_phase_clock.matrix import interval

def audit(folder):
    summary=json.loads((folder/"match-summary.json").read_bytes())
    plan=json.loads((folder/"protocol.json").read_bytes())
    panels={}
    for arm,official in summary.items():
        totals=Counter();reasons=Counter();scores={};examples=[];active=0;released=[];spent=[]
        for spec_path in sorted((folder/"match").glob(arm+"-*/spec.json")):
            spec=json.loads(spec_path.read_bytes());dest=spec_path.parent
            side=spec["color"];offset=int(side=="black")
            game=json.load(gzip.open(dest/"replay.json.gz","rt"))
            frames=game["frames"]
            pts={"1-0":float(side=="white"),"0-1":float(side=="black"),"1/2-1/2":.5}[game["result"]]
            assert json.loads((dest/"score.json").read_bytes())["points"]==pts
            assert (spec["seed"],side) not in scores
            scores[spec["seed"],side]=pts;reasons[game["reason"]]+=1
            receipt=json.loads((dest/"receipt.json").read_bytes())
            assert receipt["clock"]==[180,2]
            for index,command in enumerate(receipt["commands"]):
                assert "FOW_MISTY_ISSUE="+(arm if index==offset else "control") in command
                assert Path(command[command.index("--brain")+1]).name=="brain"
                expected=plan["output"]+"/brain" if index==offset else plan["reserveBrain"]
                assert command[command.index("--brain")+1].endswith("/"+expected)
            trace=list(map(json.loads,gzip.open(dest/(side+".jsonl.gz"),"rt")))
            board=referee.FowBoard();first=None;last=None
            for ply,frame in enumerate(frames[:-1]):
                move=frames[ply+1]["move"]
                legal=referee.fow_moves(board);assert board.parse_uci(move) in legal
                if ply%2==offset:
                    idx=(ply-offset)//2
                    if idx>=len(trace):
                        totals["missingFinal"]+=1;assert idx==len(trace)
                    else:
                        row=trace[idx];assert row["decision"]==idx+1 and row["move"]==move
                        source=row["decisionSource"];totals[source]+=1
                        if source=="search":
                            assert frame[side]==referee.observation(board,side=="white")
                            public_recap=False;square=None
                            if ply and row["positions"]<=32:
                                prev=frames[ply-1][side];current=frame[side]
                                own="nbrq" if offset else "NBRQ";enemy="PNBRQK" if offset else "pnbrqk"
                                lost=[j for j in range(64) if prev[j] in own and current[j] in enemy]
                                if len(lost)==1 and any(m.to_square==lost[0] for m in legal):
                                    public_recap=True;square=referee.chess.square_name(lost[0])
                                    totals["privateRecaptureTurns"]+=1;totals["tookRecapture"]+=move[2:4]==square
                            if row["recaptureEligible"]:
                                assert public_recap and arm=="recapture"
                                totals["eligible"]+=1;spent.append(row["recaptureSeconds"])
                            if row["stabilityStop"]:assert arm=="stable";released.append(row["refinementLeft"])
                            if row["recaptureChanges"] or row["stabilityStop"]:
                                last=dict(turn=idx+1,move=move,incoming=frame["move"] if ply else None,
                                          belief=row["positions"],bank=row["bank"],square=square,
                                          changes=row["recaptureChanges"],released=row["refinementLeft"])
                                if first is None:first=last
                board.push_uci(move)
            if first:
                active+=1
                if not any(e["points"]==pts for e in examples):
                    examples.append(dict(game=dest.name,side=side,points=pts,reason=game["reason"],
                                         plies=len(frames)-1,first=first,last=last))
        assert len(scores)==official["games"] and sum(scores.values())==official["points"] and active==official["activeGames"]
        pair=[(scores[s,"white"]+scores[s,"black"])/2 for s in range(plan["firstSeed"],plan["firstSeed"]+25)]
        assert interval(pair)==official["score"]
        panels[arm]=dict(audited=len(scores),points=sum(scores.values()),outcomes=dict(reasons),byColor={side:sum(v for (s,c),v in scores.items() if c==side) for side in ("white","black")},
                         counts=dict(totals),activeGames=active,examples=examples,
                         totalRefinementLeft=sum(released),totalDepth4Seconds=sum(spent))
    return dict(summaryHash=sha(folder/"match-summary.json"),panels=panels)

if __name__=="__main__":
    folder=ROOT/"results/sketch5-v6-misty-issues-8-16-2026-11-21-v1"
    with compute_slot("v6-misty-issues-independent-review"):
        result=audit(folder)
        with (ROOT/"results/local-v6-misty-issues-game-review-2026-11-21-v1.json").open("x") as f:
            json.dump(result,f,indent=2);f.write("\n")
