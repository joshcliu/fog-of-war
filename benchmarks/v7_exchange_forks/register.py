"""Seal the exchange opportunities from historical moves and positions before testing."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
import chess
import referee

NAME = "sketch5-v7-exchange-forks-2026-11-22-v1"
PANEL = ROOT/"results/arena-v7-material-2026-11-22"
PLAN = ROOT/"benchmarks/plans"/(NAME+".json")
ROSTER = HERE/"origins.json"
TEAM = "be376c75a2334ec0b6e93a46d7e2a78a"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_new(path, data):
    with path.open("x") as stream:
        json.dump(data,stream,sort_keys=True,separators=(",",":"))
        stream.write("\n")


def opportunity(board, move):
    if board.piece_type_at(move.from_square) not in (chess.KNIGHT,chess.BISHOP,chess.ROOK,chess.QUEEN):
        return False
    board.push(move)
    try:
        if board.is_attacked_by(board.turn,board.king(not board.turn)):
            return False
        # No later moves or outcomes enter eligibility. A quiet sacrifice that
        # induces a terminal attack after recapture is kept as a separate example.
        for reply in referee.fow_moves(board):
            if reply.to_square!=move.to_square:
                continue
            board.push(reply)
            safe=not board.is_attacked_by(board.turn,board.king(not board.turn))
            board.pop()
            if safe:
                return True
        return False
    finally:
        board.pop()


def origins():
    manifest=json.loads((PANEL/"manifest.json").read_text())
    cases=[]
    for item in manifest["files"]:
        path=PANEL/"replays"/(item["id"]+".json")
        assert sha(path)==item["sha256"]
        data=json.loads(path.read_text())
        side="white" if data["whitePlayerId"]==TEAM else "black"
        assert data[side+"Version"]==7
        board=referee.FowBoard()
        for ply,after in enumerate(data["frames"][1:]):
            move=chess.Move.from_uci(after["move"])
            if data["id"]=="fcjs0bw8":
                enroll=ply==64
            elif data["id"]=="nuv7pdtu":
                enroll=ply==46
            else:
                enroll=(12<=ply<=64 and board.turn==(side=="white") and opportunity(board,move))
            if enroll:
                assert board.turn==(side=="white")
                cases.append(dict(id=data["id"],side=side,ply=ply,archived=move.uci(),
                                  prefix=data["frames"][:ply+1],sourceSha256=sha(path)))
                break
            board.push(move)
    dev=[r for r in cases if r["id"] in ("fcjs0bw8","nuv7pdtu")]
    assert len(dev)==2
    field=sorted((r for r in cases if r not in dev),key=lambda r:hashlib.sha256(("exchange-risk-v1/"+r["id"]).encode()).hexdigest())
    selected=[]
    for color in ("white","black"):
        group=[r for r in field if r["side"]==color]
        assert len(group)>=12,(color,len(group))
        selected.extend(group[:12])
    for index,r in enumerate(selected+dev):
        r.update(illustration=r in dev,seed=2823470001+16*index)
    return selected+dev,dict(Counter(r["side"] for r in field))


def main():
    cases,pool=origins()
    save_new(ROSTER,dict(cases=cases,eligible=pool))
    base=json.loads((ROOT/"benchmarks/plans/sketch5-v7-expert-choice-forks-2026-11-22-v1.json").read_text())
    parent=ROOT/base["output"]
    files=[ROSTER, *HERE.glob("*.py"),HERE/"exchange.inc",HERE/"contract.cpp",HERE/"design.md",ROOT/"scripts/remote_compute.py",ROOT/"scripts/remote_worker.py"]
    pins={str(f.relative_to(ROOT)):sha(f) for f in files}
    # Inherit the pinned runtime and check the actual fork laboratory sources.
    remote={k:v for k,v in (base["remoteHashes"]|base["hashes"]).items() if k not in pins}
    for f in [parent/"build.json",parent/"brain",*(parent/"sources").iterdir()]:
        remote[str(f.relative_to(ROOT))]=sha(f)
    save_new(PLAN,dict(id=NAME,output="results/"+NAME,laboratory=base["output"],roster=str(ROSTER.relative_to(ROOT)),
        frozenExperiment=base["frozenExperiment"],stockfish=base["stockfish"],modelPython=base["modelPython"],
        hashes=pins,remoteHashes=remote,resources=dict(base["resources"],maximumWorkers=26),
        bootstrapSeed=2823499917,clock=[180,2],design=str((HERE/"design.md").relative_to(ROOT))))
    print(len(cases),pool)


if __name__=="__main__":
    main()

