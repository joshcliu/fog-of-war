"""Qualify a full-information expert only where Fogitos privately established an exact board."""
from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import chess.engine
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save, sha
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opening_plans.information_balance import PROBE, worlds

PLAN = ROOT / "benchmarks/plans/local-v6-singleton-chess-2026-11-19.json"


def key(*args):
    return sha256("/".join(str(a) for a in args).encode()).hexdigest()


def replay(path):
    with gzip.open(path, "rt") as stream:
        return json.load(stream)


def select(p):
    cases, counts = [], Counter()
    for panel in p["panels"]:
        root = ROOT / f"results/sketch5-rc1-historical-{panel}-2026-11-19-v1/match"
        dirs = sorted(root.glob("*-reserve"))
        assert len(dirs) == 72
        for d in dirs:
            side = d.name.split("-")[-2]
            frames = replay(d / "replay.json.gz")["frames"]
            with gzip.open(d/(side+".jsonl.gz"),"rt") as stream:
                logs = list(map(json.loads,stream))
            choices = []
            for i, row in enumerate(logs):
                ply = 2*i + int(side=="black")
                if 10<=ply<=60 and ply+1<len(frames) and row.get("decisionSource")=="search" and row.get("positions")==1 and row.get("overflowUpdates")==0 and row.get("approximateBelief") is False:
                    choices.append(ply)
            counts[panel+"Games"] += 1
            counts[panel+"EligibleTurns"] += len(choices)
            if not choices:
                continue
            ply = min(choices,key=lambda t:key(p["id"],panel,d.name,t))
            cases.append(dict(panel=panel,game=d.name,side=side,ply=ply,directory=str(d.relative_to(ROOT)),
                              opening=" ".join(f["move"] for f in frames[1:9]),
                              replaySha256=sha(d/"replay.json.gz"),traceSha256=sha(d/(side+".jsonl.gz"))))
    return sorted(cases,key=lambda c:key(p["id"],c["game"],"case-order")),counts


def private_fen(case, frames):
    side = case["side"]
    operations = []
    for i, frame in enumerate(frames[:case["ply"]+1]):
        if i>0 and i%2==int(side=="white"):
            operations.append("move "+frame["move"])
        operations.append(frame[side])
    states = worlds(side,tuple(operations))
    if len(states)!=1:
        raise ValueError(f"Private reconstruction produced {len(states)} boards")
    return next(iter(states))


def proposal(fen,native,engine):
    position = chess.Board(fen)
    if not position.is_valid():
        return {"reason":"invalid for orthodox chess"}
    ours = chess.Move.from_uci(native)
    if ours not in position.legal_moves:
        return {"reason":"native move is legal only under fog rules"}
    limit = chess.engine.Limit(depth=10)
    analysis = engine.analyse(position,limit,game=object())
    assert analysis["depth"]>=10
    best = analysis["pv"][0]
    if best==ours:
        return {"reason":"same action"}
    compared = engine.analyse(position,limit,game=object(),multipv=2,root_moves=[ours,best])
    assert all(r["depth"]>=10 for r in compared)
    values = {r["pv"][0].uci():r["score"].pov(position.turn).score() for r in compared}
    assert set(values)=={native,best.uci()}
    result = {"proposal":best.uci(), "values":values}
    if None in values.values():
        return dict(result,reason="orthodox mate score")
    advantage = values[best.uci()]-values[native]
    after = referee.FowBoard(fen)
    after.push_uci(best.uci())
    unsafe = after.is_attacked_by(after.turn,after.king(not after.turn))
    return dict(result, centipawns=advantage, immediatelyUnsafe=unsafe,
                reason="exposed king" if unsafe else "below margin" if advantage<100 else "qualifies")


def main():
    plan = read(PLAN)
    out = ROOT/"results"/plan["id"]
    out.mkdir(exist_ok=False)
    cases, counts = select(plan)
    save(out/"selected.json",cases)
    unique = set()
    rows = []
    binary = ROOT/"reference/assets/stockfish14"
    with chess.engine.SimpleEngine.popen_uci(str(binary)) as engine:
        engine.configure({"Threads":1,"Hash":16})
        for c in cases:
            d = ROOT/c["directory"]
            frames = replay(d/"replay.json.gz")["frames"]
            fen = private_fen(c,frames)
            native = frames[c["ply"]+1]["move"]
            with gzip.open(d/(c["side"]+".jsonl.gz"),"rt") as stream:
                log = list(map(json.loads, stream))[c["ply"]//2]
            assert native == log["move"]
            answer = {"reason":"duplicate FEN"} if fen in unique else proposal(fen,native,engine)
            unique.add(fen)
            rows.append(dict(**c,fen=fen,native=native,**answer))
    save(out/"proposals.json",rows)
    for row in rows:
        frames = replay(ROOT/row["directory"]/"replay.json.gz")["frames"]
        board = referee.FowBoard()
        for f in frames[1:row["ply"]+1]:
            board.push_uci(f["move"])
        assert row["fen"] == board.fen(en_passant="fen")
        private = referee.FowBoard(row["fen"])
        assert set(referee.fow_moves(private)) == set(referee.fow_moves(board))
        if "proposal" in row:
            assert board.parse_uci(row["proposal"]) in referee.fow_moves(board)
    passed = [r for r in rows if r["reason"]=="qualifies"]
    by_panel = Counter(r["panel"] for r in passed)
    families = len({r["opening"] for r in passed})
    gate = (len(passed)>=12 and all(by_panel[k]>=4 for k in plan["panels"]) and
            len({r["side"] for r in passed})==2 and families>=8)
    summary = dict(selected=len(rows), distinctFens=len(unique), counts=counts,
                   decisions=Counter(r["reason"] for r in rows), qualifyingByPanel=by_panel,
                   qualifyingOpenings=families, proceedToForks=gate, source=sha(Path(__file__)),
                   protocol=sha(PLAN), probe=sha(PROBE), stockfish=sha(binary), proposals=sha(out/"proposals.json"))
    save(out/"summary.json",summary)
    print(json.dumps(summary))


if __name__=="__main__":
    with compute_slot("Exact known-board Stockfish routing diagnostic"):
        main()
