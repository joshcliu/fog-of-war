"""Qualify the actual candidate in the Linux wire protocol before admitting games."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.private_danger.balance_contract import check
from benchmarks.private_danger.build_balanced import OUT, NAME
from benchmarks.submission_composition.study import unpack, read, save
import chess
import referee


def preflight(plan):
    folder=ROOT/"results"/(plan["id"]+"-preflight")
    folder.mkdir()
    qualification=check()
    assert qualification["archiveSha256"]==plan["archiveSha256"]
    reference=ROOT/"results"/(plan["censusOrigin"]+"-preflight")
    assert read(reference/"qualification.json")["passed"]
    package=folder/"package"
    unpack(OUT,package,plan["archiveSha256"])
    path=folder/"candidate.jsonl"
    cmd=[str(ROOT/plan["python"]),"-I","-S","-B",str(package/"launch.py"),
         "--seed",str(plan["preflightSeed"]),"--metrics",str(path)]
    bot=referee.Bot(cmd,True,180,2)
    origin=read(ROOT/"benchmarks/plans"/(plan["censusOrigin"]+".json"))
    assert plan["preflightSeed"] == origin["preflightSeed"]  # identical first-move parity fixture
    board=referee.FowBoard()
    try:
        bot.observe(referee.observation(board, True),0)
        move, _=bot.move(180)
    finally:
        bot.close()
    row,=map(json.loads,path.read_text().splitlines())
    first=read(reference/"qualification.json")["receipts"]["release"]
    assert {k:row[k] for k in first}==first and row["move"]==move
    assert read(path.with_suffix(".launch.json"))["candidate"]==NAME
    assert chess.Move.from_uci(move) in referee.fow_moves(board) and row["kingRootBalance"] is None
    save(folder/"qualification.json",dict(**qualification,wireFirstMove=move,parentCompared=first))


if __name__=="__main__":
    with compute_slot("qualify the balanced roots bot on the Linux wire"):
        preflight(read(Path(sys.argv[1])))
