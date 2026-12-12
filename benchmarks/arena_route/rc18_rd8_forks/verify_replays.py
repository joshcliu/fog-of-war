"""Replay every completed branch through the independent MIT referee, including fog and clock invariants."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/"vendor/mit-starter"))
import referee


def verify(directory):
    plan=json.loads((directory/"dispatch.json").read_text())
    assert len(plan["inputs"])>0
    boards={r["id"]:r for r in json.loads((directory/"panel.json").read_text())}
    rows=[json.loads(s) for s in (directory/"closed.jsonl").read_text().splitlines()]
    totals=Counter()
    for r in rows:
        case=boards[r["id"]];prefix=referee.FowBoard()
        repeats=Counter({referee.position_key(prefix):1})
        for uci in case["moves"]:
            assert not referee.outcome(prefix,repeats)
            m=referee.chess.Move.from_uci(uci);assert m in referee.fow_moves(prefix)
            prefix.push(m);repeats[referee.position_key(prefix)]+=1
        assert prefix.fen(en_passant="fen",promoted=True)==case["fen"]
        loc=directory/"pairs"/f"board{r['id']:02}-s{r['seed']}"
        for arm,m in (("rd8","d7d8"),("rg1","g6g1")):
            branch=json.loads(gzip.decompress((loc/(arm+".json.gz")).read_bytes()))
            assert m==branch["move"] and branch["ending"]["failedSide"] is None
            trace=[m]+branch["moves"];frames=branch["frames"];assert len(trace)==len(frames)
            board=prefix.copy();rep=repeats.copy();before=None
            for uci,frame in zip(trace,frames):
                assert not referee.outcome(board,rep)
                move=referee.chess.Move.from_uci(uci);assert move in referee.fow_moves(board)
                side=int(not board.turn);board.push(move);rep[referee.position_key(board)]+=1
                clocks=frame["clocks"]
                assert frame==referee.make_frame(board,clocks,uci)
                assert min(clocks)>0 and (before is not None or clocks==r["clocks"])
                if before is not None:
                    assert abs(before[1-side]-clocks[1-side])<1e-5
                    assert clocks[side]<=before[side]+2+1e-5
                before=clocks
            outcome=referee.outcome(board,rep)
            assert outcome==(branch["ending"]["result"],branch["ending"]["reason"])
            assert max(abs(a-b) for a,b in zip(before,branch["finalClocks"]))<1e-5
            totals["branches"]+=1;totals["fullRefereeFrames"]+=len(frames)
        totals["snapshotPairs"]+=1
    assert totals["snapshotPairs"]==96 and totals["branches"]==192
    return dict(refereeSource=str(Path(referee.__file__).relative_to(HERE.parents[2])),**totals,
                allFogFramesMatch=True,allMovesLegal=True,allClockTransitionsValid=True,allTerminalVerdictsMatch=True)

if __name__=="__main__":print(json.dumps(verify(Path(sys.argv[1])),indent=2))
