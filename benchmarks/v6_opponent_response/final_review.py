"""Recount the complete normal match and inspect where matched games diverged."""
from collections import Counter,defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_belief_parallel.playing import audit_replay

def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main(out):
    plan=read(out/"protocol.json")
    assert sha(out/"protocol.json")==sha(ROOT/"benchmarks/plans"/(plan["id"]+".json"))
    summary=read(out/"match-summary.json")
    cert=read(out/"qualification.json")
    assert sha(out/"brain")==cert["challenger"]
    assert sha(ROOT/plan["reserveBrain"])==cert["opponent"]==plan["remoteHashes"][plan["reserveBrain"]]
    engine=ROOT/plan["stockfish"]
    if not engine.is_file():
        engine=ROOT/"results/sketch5-obscuro-overflow-arena-release-2026-11-18/assets/stockfish14"
    assert sha(engine)==cert["stockfish"]==plan["remoteHashes"][plan["stockfish"]]
    cells=defaultdict(Counter)
    pairs=defaultdict(dict)
    examples={}
    for stage in ("safety","match"):
        specs=read(out/(stage+"-fixtures.json"))
        assert len(specs)==len({s["id"] for s in specs})==(8 if stage=="safety" else 100)
        for spec in specs:
            d=out/stage/spec["id"]
            assert read(d/"spec.json")==spec
            receipt=read(d/"receipt.json")
            assert receipt["clock"]==plan["safetyClock" if stage=="safety" else "clock"]
            side,arm=spec["color"],spec["arm"]
            score=read(d/"score.json")
            game=json.loads(gzip.decompress((d/"replay.json.gz").read_bytes()))
            assert game["id"]==spec["id"] and game[side]==arm
            audit_replay(game,receipt["clock"])
            points=.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==(side=="white"))
            assert points==score["points"] and game.get("failedSide")==score["failedSide"]
            moves=[f["move"] for f in game["frames"][1:]]
            focal=[]
            for i,(c,cmd) in enumerate(zip(("white","black"),receipt["commands"],strict=True)):
                challenger=c==side
                brain=plan["output"]+"/brain" if challenger else plan["reserveBrain"]
                assert cmd[cmd.index("--brain")+1].endswith("/"+brain)
                assert cmd[cmd.index("--engine")+1].endswith("/"+plan["stockfish"])
                assert cmd[cmd.index("--rounds")+1]=="0" and cmd[cmd.index("--role")+1]=="candidate"
                assert cmd[cmd.index("--seed")+1]==str(spec[c+"Seed"])
                enabled=challenger and arm=="response"
                assert cmd[1]=="FOW_PRIVATE_RESPONSE="+str(int(enabled))
                rows=[json.loads(r) for r in gzip.decompress((d/(c+".jsonl.gz")).read_bytes()).splitlines()]
                actions=moves[i::2]
                assert len(actions)-1<=len(rows)<=len(actions)+int(c==game.get("failedSide"))
                for r,action in zip(rows,actions):
                    assert action==r["move"]
                    if "iterations" in r:assert ("responseMovedUpdates" in r)==enabled
                if challenger:focal=rows[:len(actions)]
            changes=[r["decision"] for r in focal if r.get("responseMovedUpdates",0)>0]
            assert len(changes)==score["movedTurns"]
            cell=cells[f"{stage}/{arm}/{side}"]
            cell.update(games=1,points=points,wins=int(points==1),draws=int(points==.5),losses=int(points==0),
                        failed=int(bool(score["failedSide"])),turns=len(focal),changedTurns=len(changes),
                        searched=sum(r["decisionSource"]=="search" for r in focal))
            if stage!="match":continue
            pairs[spec["seed"],side][arm]=dict(points=points,moves=moves,changes=changes)
            example=f"{side}/"+str(points)
            if arm!="response" or points==.5 or score["reason"]!="King capturable" or example in examples:continue
            # First decisive fixture in the preshuffled roster, per color and outcome.
            board=referee.FowBoard()
            for m in moves:board.push_uci(m)
            loser=not board.turn
            attackers=list(board.attackers(board.turn,board.king(loser)))
            last=chess.Move.from_uci(moves[-1])
            board.pop()
            previous=game["frames"][-2]["white" if loser else "black"]
            examples[example]=dict(id=spec["id"],last=moves[-5:],plies=len(moves),focalPoints=points,
                finalMove=last.uci(),kingAlreadyAttacked=board.is_attacked_by(not loser,board.king(loser)),
                terminalAttackers=[dict(square=chess.square_name(sq),visibleBefore=previous[sq] not in "-?") for sq in attackers],
                focalSearches=score["sources"].get("search",0),changedTurns=len(changes))
    matched=Counter()
    for (seed,side),pair in pairs.items():
        a,b=pair["response"],pair["control"]
        matched["higher" if a["points"]>b["points"] else "lower" if a["points"]<b["points"] else "equal"]+=1
        for i,(x,y) in enumerate(zip(a["moves"],b["moves"])):
            if x==y:continue
            who="challenger" if i%2==int(side=="black") else "frozen"
            matched["firstDivergence_"+who]+=1
            if who=="challenger" and i//2+1 in a["changes"]:matched["firstDivergenceChallengerWithMovedPolicy"]+=1
            break
    assert len(pairs)==50
    for arm,item in summary["arms"].items():
        c=[cells[f"match/{arm}/{s}"] for s in ("white","black")]
        assert [sum(d[k] for d in c) for k in ("wins","draws","losses")]==item["wdl"]
        assert sum(d["points"] for d in c)==item["points"] and sum(d["failed"] for d in c)==item["forfeits"]
    report=dict(verifiedGames=sum(c["games"] for c in cells.values()),cells=cells,matched=matched,examples=examples,
                summary=summary,reviewer=sha(Path(__file__)))
    dest=out/"independent-review.json"
    if dest.exists():assert read(dest)==report
    else:dest.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(dict(matched=matched,arms=summary["arms"])))

if __name__=="__main__":
    with compute_slot("Audit actual moves, clocks and releases in the complete opponent-response study"):
        main(Path(sys.argv[1]))
