"""Review all complete games and reconstruct each certified attack after play."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.position_leverage.hidden_defenses import examine
from benchmarks.submission_composition.study import read, save, sha


def analyze(folder):
    p = read(folder/"protocol.json")
    assert p == read(ROOT/"benchmarks/plans"/(p["id"]+".json"))
    gate = read(folder/"gate.json")
    assert sha(ROOT/"dist/fogitos-hidden-attack-rc1.zip") == gate["archive"]
    by_seed = defaultdict(lambda:defaultdict(list))
    reasons = Counter()
    decisions = Counter()
    analyzed = []
    for spec in p["games"]:
        d = folder/spec["id"]/"game"
        summary, audit = read(d/"summary.json"),read(d/"audit.json")
        assert audit["passed"] and not summary["failure"]
        if spec["stage"] != "population":
            continue
        game = read(d/"replay.json")
        rows = {r["ply"]:r for r in map(json.loads,(d/"candidate.jsonl").read_text().splitlines())}
        board = FowBoard()
        certificates = []
        last = None
        for ply,frame in enumerate(game["frames"][:-1]):
            row = rows.get(ply)
            if row is not None:
                view = frame[spec["color"]]
                actual = row["move"]
                assert actual == game["frames"][ply+1]["move"]
                decisions[row["source"]] += 1
                counts = {chess.Piece.from_symbol(p):n for p,n in Counter(board.board_fen().replace("/","")).items() if p.isalpha()}
                weights = {1:1,2:3,3:3,4:5,5:9,6:0}
                material = sum(n*weights[p.piece_type]*(1 if p.color==board.turn else -1) for p,n in counts.items())
                last = dict(ply=ply,move=actual,source=row["source"],worlds=row["currentWorlds"],
                            visibleSquares=64-view.count("?"),clock=frame["clocks"][ply%2],trueMaterialLead=material)
                t = row.get("hiddenAttack")
                if t and t["status"] == "certified":
                    pair = tuple(t["pair"])
                    truth = examine(board.fen(en_passant="fen"),view,{m.uci() for m in fow_moves(board)},pair,True).get(pair,{})
                    certificates.append(dict(ply=ply, native=t["original"],pair=pair,chosen=actual,switched=t["applied"],
                                privateWorlds=len(row["roots"]),certifiedOnActualBoard=bool(truth.get("gain")),
                                actualSafeReplies=truth.get("safeReplies"),nextOpponentMove=game["frames"][ply+2]["move"] if ply+2<len(game["frames"]) else None))
            board.push_uci(game["frames"][ply+1]["move"])
        assert len(certificates)==audit["certified"]
        reasons[summary["reason"]]+=1
        by_seed[spec["opponent"]][spec["seed"]].append(summary["score"])
        analyzed.append(dict(id=spec["id"],side=spec["color"],opponent=spec["opponent"],points=summary["score"],
                        reason=summary["reason"],lastDecision=last,certificates=certificates))
    rng=random.Random(121110099)
    scores={}
    for opp,seeds in by_seed.items():
        assert len(seeds)==12 and all(len(pair)==2 for pair in seeds.values())
        pair_means=[mean(v) for v in seeds.values()]
        draws=sorted(mean(rng.choices(pair_means,k=12)) for _ in range(5000))
        points=sum(map(sum,seeds.values()))
        assert points==gate["results"][opp]["points"]
        scores[opp]=dict(points=points,colorPair95=[draws[124],draws[4874]])
    save(folder/"replay-review.json",dict(scores=scores,reasons=reasons,decisions=decisions,games=analyzed))


if __name__=="__main__":
    with compute_slot("review every ranked-attack full game and reconstruct the private certificates"):
        analyze(Path(sys.argv[1]))
