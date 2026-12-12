"""Postgame rules audit for the four registered two-core deadline fixtures."""
from pathlib import Path
import gzip
import hashlib
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_provisional_search.study import exposed, referee
from benchmarks.v6_checkpoint_handoff.study import save


def audit(directory):
    summary=json.loads((directory/"summary.json").read_bytes())
    protocol=json.loads((directory/"protocol.json").read_bytes())
    assert summary["binarySHA256"]==hashlib.sha256((directory/"cow-filter").read_bytes()).hexdigest()
    cases=[]
    for i,(registered,row) in enumerate(zip(protocol["cases"],summary["cases"],strict=True)):
        assert row["case"]==registered
        folder=ROOT/registered["folder"]
        side=registered["side"]
        turn=registered["first"]
        seat=int(side=="black")
        with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:
            actual=next(r for r in map(json.loads,f) if r["decision"]==turn)
        with gzip.open(folder/"replay.json.gz","rt") as f:
            frames=json.load(f)["frames"]
        ply=2*(turn-1)+seat
        board=referee.FowBoard()
        for frame in frames[1:ply+1]:
            board.push_uci(frame["move"])
        assert board.turn==(side=="white") and abs(frames[ply]["clocks"][seat]-actual["bank"])<.002
        with (directory/str(i)/"helper.log").open() as f:
            reply,primary=map(json.loads,f)
        assert reply==row["trials"]["helper"]["reply"] and primary==row["trials"]["helper"]["primary"]
        assert actual["move"]==frames[ply+1]["move"]
        roots=[referee.FowBoard(fen) for fen in reply["privateRoots"]]
        assert roots and all(referee.observation(b,b.turn)==frames[ply][side] for b in roots)
        outcomes={}
        for name,move in (("archived",actual["move"]),("helper",reply["move"])):
            outcomes[name]=dict(move=move,actualBoardKingExposed=exposed(board,move),
                                sampledBoardsKingExposed=sum(exposed(b,move) for b in roots))
        cases.append(dict(side=side,turn=turn,actualSource=actual["decisionSource"],
                          roots=len(roots),outcomes=outcomes,
                          beforeUpdateFinished=row["beforePrimary"],beforeCutoff=row["withinDeadline"]))
    save(directory/"audit.json",dict(cases=cases,fullGames=0,
        note="Immediate exposure after each alternative, graded after the decision. Sample counts are unweighted. Neither branch was played to terminal."))
    return cases


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1]).resolve()),indent=2))

