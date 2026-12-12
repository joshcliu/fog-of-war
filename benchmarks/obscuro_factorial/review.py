"""Independently check the finished match and describe widths and failure modes."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, make_frame, position_key, outcome


def load_gz(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def read_lines(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(s) for s in f]


def review(directory):
    published=json.loads((directory/"factorial.json").read_text())
    plan=json.loads((directory/"protocol.json").read_text())
    rows=[json.loads(r) for r in (directory/"completed.jsonl").read_text().splitlines()]
    scored=[r for r in rows if r["stage"]=="match"]
    seeds=range(plan["firstSeed"],plan["firstSeed"]+plan["pairs"])
    arms=plan["design"]["arms"]
    expected={(arm,seed,side) for arm in arms for seed in seeds for side in ("white","black")}
    assert len(scored)==len(expected) and {(r["panel"],r["seed"],r["color"]) for r in scored}==expected
    grouped=defaultdict(list)
    for row in scored:
        g=directory/"match"/row["id"]
        replay=load_gz(g/"replay.json.gz"); fs=replay["frames"]
        board=FowBoard(); counts=Counter({position_key(board):1})
        for i,f in enumerate(fs):
            if i:
                assert outcome(board,counts) is None
                move=chess.Move.from_uci(f["move"])
                assert move in fow_moves(board)
                board.push(move); counts[position_key(board)]+=1
                a=(i-1)%2
                assert f["clocks"][1-a]==fs[i-1]["clocks"][1-a]
                assert 0 < f["clocks"][a] <= fs[i-1]["clocks"][a]+2.001
            assert dict(f)==make_frame(board,f["clocks"],f["move"])
        failed=replay.get("failedSide")
        if not failed: assert outcome(board,counts)==(replay["result"],replay["reason"])
        else: assert outcome(board,counts) is None and failed in ("white","black")
        assert replay["timeControl"]=={"baseSeconds":180,"incrementSeconds":2}
        expected_points=.5 if replay["result"]=="1/2-1/2" else float((replay["result"]=="1-0")==(row["color"]=="white"))
        assert row["points"]==expected_points and row["failedSide"]==failed and row["ok"]
        side=row["color"]; path=g/(side+".jsonl.gz")
        metrics=read_lines(path) if path.exists() else []
        moves=[f["move"] for f in fs[1+int(side=="black")::2]]
        assert [r["move"] for r in metrics[:len(moves)]]==moves
        other="white" if side=="black" else "black"
        other_path=g/(other+".jsonl.gz")
        opp=read_lines(other_path) if other_path.exists() else []
        group=dict(row=row, metrics=metrics, emergencyEnd=bool(opp and opp[-1].get("source")=="emergency"),
                   candidateForfeit=failed==side)
        if failed:
            group["failureDetail"]=replay.get("privateDiagnostics",{}).get(failed,"").strip().splitlines()[-1:]
        grouped[row["panel"]].append(group)

    out={}
    for arm,games in sorted(grouped.items()):
        scores=Counter(g["row"]["points"] for g in games)
        assert scores[1]+scores[.5]/2==published["arms"][arm]["points"]
        ms=[m for g in games for m in g["metrics"]]; target=int(arm.split("-")[0])
        big=[m for m in ms if m["positions"]>=256]
        out[arm]=dict(points=scores[1]+scores[.5]/2, wins=scores[1],draws=scores[.5],losses=scores[0],
            byColor={c:sum(g["row"]["points"] for g in games if g["row"]["color"]==c) for c in ("white","black")},
            kingWinsWithMistyEmergency=sum(g["emergencyEnd"] and g["row"]["reason"]=="King capturable" and g["row"]["points"]==1 for g in games),
            overflowGames=sum(g["row"]["overflow"]>0 for g in games),
            failures=[dict(id=g["row"]["id"],who="Obscuro" if g["candidateForfeit"] else "Misty",reason=g["row"]["reason"],
                           stderrTail=[s[:180] for s in g["failureDetail"]]) for g in games if g["row"]["failedSide"]],
            turns=len(ms),carriedTurns=sum(m["carriedWorlds"]>0 for m in ms),
            opponentIndistinguishableTurns=sum(m["offPathWorlds"]>0 for m in ms),
            aboveTarget=sum(m["rootWorlds"]>target for m in ms),largeBeliefTurns=len(big),
            medianActualRootsLargeBelief=statistics.median(m["rootWorlds"] for m in big))
    return out


if __name__=="__main__":
    d=Path(sys.argv[1])
    result=review(d)
    (d/"independent-review.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
