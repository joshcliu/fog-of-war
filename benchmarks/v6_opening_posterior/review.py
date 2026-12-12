"""Rebuild private history keys and verify the released opponent in every played game."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_belief_parallel.playing import audit_replay


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(directory):
    protocol=read(directory/"protocol.json")
    build=read(directory/"qualification.json")
    assert sha(directory/"brain")==build["binary"]
    assert build["opponent"]==protocol["remoteHashes"][protocol["reserveBrain"]]
    assert sha(directory/"table.tsv")==protocol["tableHash"]
    for name,expected in build["sources"].items():
        assert sha(directory/"sources"/name)==expected
    table=defaultdict(dict)
    for line in (directory/"table.tsv").read_text().splitlines():
        key,fen,probability=line.split("\t")
        table[key][fen]=float(probability)
    sides=("white","black")
    roster=read(directory/"match-fixtures.json")
    assert len({g["id"] for g in roster})==50
    pairs=defaultdict(list)
    cells={side:Counter() for side in sides}
    terminals=Counter()
    by_opening=defaultdict(list)
    short_losses=[]
    examples={}
    for spec in roster:
        game=directory/"match"/spec["id"]
        side=spec["color"]
        idx=sides.index(side)
        receipt=read(game/"receipt.json")
        for j,cmd in enumerate(receipt["commands"]):
            binary=protocol["output"]+"/brain" if j==idx else protocol["reserveBrain"]
            assert cmd[cmd.index("--brain")+1].endswith("/"+binary)
            assert int(cmd[cmd.index("--seed")+1])==spec[sides[j]+"Seed"]
            assert any(c.startswith("FOW_OPENING_POSTERIOR=") for c in cmd)==(j==idx)
        replay=json.loads(gzip.decompress((game/"replay.json.gz").read_bytes()))
        audit_replay(replay,protocol["clock"])
        row=read(game/"score.json")
        with gzip.open(game/(side+".jsonl.gz"),"rt") as stream:
            turns={r["decision"]:r for r in map(json.loads,stream)}
        points=.5 if replay["result"]=="1/2-1/2" else float((replay["result"]=="1-0")==(side=="white"))
        assert points==row["points"] and row["failedSide"]==replay.get("failedSide")
        pairs[spec["seed"]].append((side,spec["whiteSeed"],spec["blackSeed"]))
        cell=cells[side]
        cell["games"]+=1
        cell["points"]+=points
        moves=[frame["move"] for frame in replay["frames"][1:]]
        by_opening[(side," ".join(moves[:2]))].append(points)
        board=referee.FowBoard()
        hist=side[0]
        used=False
        for ply,frame in enumerate(replay["frames"]):
            if ply:
                move=board.parse_uci(frame["move"])
                if board.turn==(side=="white") and ply<8: hist+="|a:"+move.uci()
                board.push(move)
            t=1+ply//2
            if ply<8:
                assert frame[side]==referee.observation(board,side=="white")
                hist+="|o:"+frame[side]
            if ply%2!=idx or t not in turns: continue
            trace=turns[t]
            if trace.get("decisionSource")=="search":
                assert trace["openingKey"]==(t<=4 and hist in table)
            if trace.get("openingMassMoved",0)>1e-8:
                used=True
                cell["reweightedTurns"]+=1
                if board.fen(en_passant="fen",promoted=True) in table[hist]:
                    cell["actualBoardInHistoricalTable"]+=1
        cell["activeGames"]+=used
        terminals[(side,row["reason"])]+=1
        outcome="win" if points==1 else "loss" if points==0 else "draw"
        if moves and outcome in ("win","loss"):
            key=side+" "+outcome
            if len(moves)<examples.get(key,{"plies":99999})["plies"]:
                before=referee.FowBoard()
                for u in moves[:-1]:before.push(before.parse_uci(u))
                who=sides[int(not before.turn)]
                king=before.king(before.turn)
                examples[key]=dict(id=spec["id"],plies=len(moves),playingSide=who,reason=row["reason"],lastMove=moves[-1],
                                   kingBefore=chess.square_name(king) if king is not None else None,
                                   lastPrivateView=replay["frames"][-2][who],firstEightPlies=moves[:8])
        if points==0 and len(moves)<=12:
            short_losses.append(dict(id=spec["id"],candidate=side,moves=moves))
    for fixtures in pairs.values():
        assert len(fixtures)==2 and len({x[0] for x in fixtures})==2 and len({x[1:] for x in fixtures})==1
    assert len(pairs)==25
    summary=read(directory/"match-summary.json")
    assert summary["points"]==sum(c["points"] for c in cells.values())
    report=dict(summary=summary,byColor=cells,examples=examples,shortLosses=short_losses,
                openings=[dict(side=k[0],moves=k[1],games=len(v),points=sum(v)) for k,v in sorted(by_opening.items())],
                terminalCounts={str(k):v for k,v in terminals.items()},reviewer=sha(Path(__file__)))
    file=directory/"replay-audit.json"
    if file.exists():
        assert read(file)==report
    else:
        file.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(cells))


if __name__=="__main__":
    with compute_slot("Local complete opening posterior replay audit"):
        audit(Path(sys.argv[1]))

