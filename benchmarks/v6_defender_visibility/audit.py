"""Independently join frozen forecasts to every eligible held-out referee decision."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from math import log
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
import referee


def read_gz(path):
    with gzip.open(path) as f:
        return json.load(f)


def audit(folder):
    p = json.loads((folder/"protocol.json").read_bytes())
    report = json.loads((folder/"result.json").read_bytes())
    assert (folder/"protocol.json").read_bytes() == (ROOT/"benchmarks/plans"/(p["id"]+".json")).read_bytes()
    rows = read_gz(folder/"test-forecasts.json.gz")
    by_key = {(r["cohort"],r["id"],r["ply"]):r for r in rows}
    assert len(rows) == len(by_key)
    losses = defaultdict(lambda:defaultdict(list))
    labels = Counter()
    offenders = []
    for g in p["roster"]:
        if g["split"] != "test": continue
        archived = ROOT/g["folder"]
        for filename, digest in g["hashes"].items():
            assert hashlib.sha256((archived/filename).read_bytes()).hexdigest() == digest
        s = json.loads((archived/"spec.json").read_bytes())
        side = s["color"] == "black"
        name = "white" if side else "black"
        game = read_gz(archived/"replay.json.gz")
        board = referee.FowBoard()
        for ply, fr in enumerate(game["frames"][1:]):
            move = board.parse_uci(fr["move"])
            if board.turn == side and ply >= 8:
                menu = referee.fow_moves(board)
                risky = set()
                for candidate in menu:
                    board.push(candidate)
                    if board.is_attacked_by(board.turn,board.king(side)):
                        risky.add(candidate)
                    board.pop()
                if 0 < len(risky) < len(menu):
                    r = by_key.pop((g["cohort"],s["id"],ply))
                    found = int(move in risky)
                    before = bool(board.attackers(not side, board.king(side)))
                    kind = "direct" if before else "selfExposure"
                    assert r["kind"] == kind and r["observed"] == found and r["move"] == fr["move"]
                    labels[kind] += found
                    for model,prob in r["probabilities"].items():
                        losses[model][g["opening"]].append(-log(prob if found else 1-prob))
                    if found:
                        attackers = []
                        current_view = game["frames"][ply][name]
                        board.push(move)
                        for sq in board.attackers(not side,board.king(side)):
                            attackers.append(dict(square=referee.chess.square_name(sq),visible=current_view[sq]!="?"))
                        board.pop()
                        offenders.append(dict(game=g["folder"],ply=ply,move=move.uci(),kind=kind,
                            sources=attackers,unsafe=len(risky),legal=len(menu),p=r["probabilities"]))
            board.push(move)
    assert not by_key
    scores = {k:mean(mean(v) for v in openings.values()) for k,openings in losses.items()}
    for k,v in scores.items():
        assert abs(v-report["models"][k]["logLoss"]) < 1e-8
    assert sum(labels.values()) == report["positives"] and len(rows) == report["eligible"]
    out = dict(logLoss=scores,outcomes=labels,rows=len(rows),observedLosses=offenders,
        allSourcesHidden=sum(all(not a["visible"] for a in row["sources"]) for row in offenders))
    with (folder/"independent-audit.json").open("x") as f:
        json.dump(out,f,indent=2)
        f.write("\n")
    print(json.dumps({k:v for k,v in out.items() if k!="observedLosses"}))


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
