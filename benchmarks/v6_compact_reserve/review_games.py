"""Review the historical game context after grading the private recovery comparison."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.overflow_fork.family import referee


def view_of(board, side):
    king=board.king(side)
    view=referee.observation(board,side)
    attackers=board.attackers(not side,king)
    return dict(king=referee.chess.square_name(king),
                attackers=[dict(square=referee.chess.square_name(s),piece=board.piece_at(s).symbol(),
                                seen=view[s]!="?") for s in attackers])


def audit(study):
    result=json.loads((study/"summary.json").read_text())
    cases=[]
    for path in sorted(study.glob("case-*/spec.json")):
        spec=json.loads(path.read_text())
        arms={a["mode"]:a for a in json.loads((path.parent/"result.json").read_text())["arms"]}
        directory=Path(spec["receipt"]).parent
        with gzip.open(directory/"replay.json.gz","rt") as stream:
            game=json.load(stream)
        with gzip.open(directory/(spec["side"]+".jsonl.gz"),"rt") as stream:
            logs=[json.loads(line) for line in stream]
        white=spec["side"]=="white"
        focal=logs[spec["decision"]-1]
        ply=2*(spec["decision"]-1)+int(not white)
        frames=game["frames"]
        board=referee.FowBoard()
        assert focal["move"]==frames[ply+1]["move"] and abs(focal["bank"]-spec["bank"])<1e-5
        for f in frames[1:ply+1]:
            board.push(board.parse_uci(f["move"]))
        assert board.turn==white and referee.observation(board,white)==frames[ply][spec["side"]]
        before=view_of(board,white)
        board.push(board.parse_uci(focal["move"]))
        after=view_of(board,white)
        for frame in frames[ply+2:]:
            board.push(board.parse_uci(frame["move"]))
        points={"1-0":int(white),"0-1":int(not white),"1/2-1/2":0.5}[game["result"]]
        cases.append(dict(id=spec["id"],color=spec["side"],ownMoveNumber=spec["decision"],origin=str(directory),
                historicalPoints=points,historicalTermination=game["reason"],historicalFocalMove=focal["move"],
                historicalFocalSource=focal["decisionSource"],laterOwnMoves=len(logs)-spec["decision"],
                laterSources=dict(Counter(r["decisionSource"] for r in logs[spec["decision"]:])),
                focalBefore=before,focalAfter=after,final=view_of(board,white),
                flatRecovered=arms["flat"]["completed"],packedRecovered=arms["packed"]["completed"],
                packedEndpoints=arms["packed"]["verifiedEndpoints"]))
    assert set(result["gained"])=={c["id"] for c in cases if c["packedRecovered"] and not c["flatRecovered"]}
    return dict(summary=result,cases=cases)


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
