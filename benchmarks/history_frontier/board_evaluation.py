"""Post-game full-board Stockfish and material trajectories for the frozen factorial."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
import hashlib
import json
import os
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import chess.engine
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_analysis.material_history import material

COHORT = ROOT / "results/sketch5-history-frontier-factorial-2026-11-17-v2"
ENGINE = ROOT / ".build/misty-macos-descendant-diagnostic-v1/stockfish/stockfish/stockfish-macos-m1-apple-silicon"
OUT = COHORT / "true-board-stockfish18"
DEPTH = 12
RECHECK = 16


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=1, allow_nan=False)+"\n")
    os.replace(temp, path)


def evaluate(engine, board, color, depth):
    if not board.is_valid():
        return {"invalidStandardStatus": int(board.status())}
    if board.is_checkmate():
        return {"mate": 0, "favorable": board.turn != color}
    if board.is_stalemate() or board.is_insufficient_material():
        return {"cp": 0}
    info = engine.analyse(board, chess.engine.Limit(depth=depth), game=object(),
                          info=chess.engine.INFO_SCORE | chess.engine.INFO_BASIC)
    assert info["depth"] >= depth and not info.get("lowerbound") and not info.get("upperbound"), info
    score = info["score"].pov(color)
    if score.is_mate():
        return {"mate": score.mate(), "favorable": score.score(mate_score=100000)>0}
    return {"cp": score.score()}


def ordered(score):
    if "cp" in score:
        return score["cp"]
    if "mate" in score:
        return (100000 - abs(score["mate"])) * (1 if score["favorable"] else -1)
    return None


def advance_orthodox(board, after, move):
    if move in board.legal_moves:
        board.push(move)
        assert board.fen(en_passant="fen") == after
        return board, False
    # Fog castling can cross attack. Re-initialize only the orthodox history.
    return chess.Board(after), True


def analyse_game(engine, spec):
    folder = COHORT/spec["arm"]/spec["id"]/"game"
    assert read(folder/"audit.json")["passed"]
    summary = read(folder/"summary.json")
    replay = read(folder/"replay.json")
    frames = replay["frames"]
    side = spec["color"] == "white"
    rows = []
    fog = referee.FowBoard()
    board = chess.Board()
    resets = []
    decisions = {r["ply"]: r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    deeper_boards = {}
    for i, frame in enumerate(frames):
        if i:
            move = fog.push_uci(frame["move"])
            board, reset = advance_orthodox(board, fog.fen(en_passant="fen"), move)
            if reset:
                resets.append(i)
        assert frame["ply"] == i and frame["board"] == "".join(
            p.symbol() if (p:=fog.piece_at(sq)) else "-" for sq in chess.SQUARES)
        terminal = i == len(frames)-1
        row = dict(ply=i, lastMove=frame["move"], material=material(fog,side))
        if not terminal:
            row["sf"] = evaluate(engine,board,side,DEPTH)
            if side==board.turn:
                trace=decisions[i]
                assert trace["move"]==frames[i+1]["move"]
                row.update(ourMove=trace["move"],currentWorlds=trace["currentWorlds"],source=trace["source"])
                deeper_boards[i]=board.copy()
        rows.append(row)
    own = [r for r in rows if "ourMove" in r]
    assert len(own)==len(decisions) and summary["score"] in (0,.5,1)
    valid = [r for r in own if ordered(r["sf"]) is not None]
    selections = {own[-1]["ply"],own[max(0,len(own)-5)]["ply"]}
    if valid:
        selections.add(max(valid,key=lambda r:ordered(r["sf"]))["ply"])
    for i in sorted(selections):
        rows[i]["sfDeep"] = evaluate(engine,deeper_boards[i],side,RECHECK)
    return dict(id=spec["id"],arm=spec["arm"],color=spec["color"],score=summary["score"],
                reason=summary["reason"],replayHash=digest(folder/"replay.json"),
                sourceHash=digest(folder/"candidate.jsonl"),orthodoxHistoryResets=resets,trajectory=rows)


def run():
    OUT.mkdir(exist_ok=True)
    protocol = read(COHORT/"protocol.json")
    specs = [g for g in protocol["games"] if g["stage"]=="population"]
    assert len(specs)==96 and len(set(s["id"] for s in specs))==96
    engine_hash = digest(ENGINE)
    def lane(batch):
        with ExitStack() as stack:
            engine = stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(ENGINE),timeout=120))
            engine.configure({"Threads":1,"Hash":32})
            for spec in batch:
                path = OUT/(spec["id"]+".json")
                if path.exists():
                    g=read(path)
                    assert (g["engineSha"],g["depth"],g["recheck"],g["scriptSha"]) == (engine_hash,DEPTH,RECHECK,digest(Path(__file__)))
                    assert g["replayHash"] == digest(COHORT/spec["arm"]/spec["id"]/"game/replay.json")
                    continue
                game = analyse_game(engine,spec)
                save(path,dict(**game,engine=engine.id["name"],engineSha=engine_hash,depth=DEPTH,
                               recheck=RECHECK,scriptSha=digest(Path(__file__))))
    with compute_slot("full-board post-game evaluation of 96 completed Fogitos games"):
        with ThreadPoolExecutor(max_workers=5) as workers:
            list(workers.map(lane,[specs[i::5] for i in range(5)]))
    print("Audited",len(list(OUT.glob("population-*.json"))),"games",flush=True)


if __name__=="__main__":
    run()
