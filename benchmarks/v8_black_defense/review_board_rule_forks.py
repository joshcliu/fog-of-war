"""Independent payoff, decision, clock and replay audit after results are fetched."""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_black_defense import study as parent
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.arena_v7_material.analyze import board_value
from benchmarks.v8_black_defense.tempo_audit import chess, referee


def read(path):
    if path.suffix == ".gz":
        return json.loads(gzip.decompress(path.read_bytes()))
    return json.loads(path.read_bytes())


def audit(directory):
    plan = read(directory/"protocol.json")
    rows = [json.loads(line) for line in (directory/"forks-closed.jsonl").read_text().splitlines()]
    assert all(x["ok"] for x in rows)
    rows = [x["row"] for x in rows]
    assert len(rows) == len({r["index"] for r in rows})
    groups = defaultdict(list)
    counts = Counter()
    cases = []
    for row in rows:
        i = row["index"]
        assert plan["origins"][i]["seed"] == row["seed"]
        folder = directory/"forks"/str(i)
        counts.update(row["probes"])
        groups["prescribed" if plan["origins"][i]["opening"] else "natural"].append(row)
        if not row["enrolled"]:
            g = read(folder/"unforked.json.gz")
            assert g["outcome"] == row["outcome"]
            audit_frames(dict(frames=g["frames"], **g["outcome"]),800)
            continue
        choice = read(folder/"choice.json")
        panel = choice["panel"]
        weights = panel["weights"]
        assert len(weights) >= 8 and math.isclose(sum(weights), 1.) and 1/sum(w*w for w in weights) >= 4
        scores = {}
        for j, move in enumerate(panel["moves"]):
            col = [v[j] for v in panel["values"]]
            mean = sum(w*v for w, v in zip(weights, col, strict=True))
            # Integrate the upper tenth, then replace exactly that tenth with the worst value.
            mass = area = 0.
            for v, w in sorted(zip(col, weights), reverse=True):
                take = min(w, .1-mass)
                area += take*v
                mass += take
                if mass >= .1:
                    break
            robust = mean-area+.1*min(col)
            for k, value in (("mean",mean), ("robust",robust)):
                assert math.isclose(value, choice["rules"]["scores"][k][move],abs_tol=1e-9)
            scores[move] = (mean, robust)
        assert max(scores, key=lambda m:scores[m][0]) == row["moves"]["native"] == choice["native"]["move"]
        assert max(scores.values(), key=lambda s:s[1])[1] - scores[row["moves"]["defense"]][1] < 1e-10
        assert row["moves"]["native"] != row["moves"]["defense"]
        prefix = read(folder/"prefix.json.gz")["frames"]
        pair = read(folder/"pair.json")["arms"]
        clocks = choice["chargedClocks"].copy()
        assert len(prefix)-1 == row["ply"] and row["ply"]%2 == 1
        board = referee.FowBoard()
        for frame in prefix[1:]:
            board.push(chess.Move.from_uci(frame["move"]))
        assert board.turn == chess.BLACK
        actual = {}
        clocks[1] += 2.
        for tag, move in row["moves"].items():
            g = read(folder/(tag+".json.gz"))
            assert g["frames"][:len(prefix)] == prefix
            focal = g["frames"][len(prefix)]
            assert focal["move"] == move and max(abs(a-b) for a,b in zip(clocks, focal["clocks"])) < 1e-4
            assert g["outcome"] == row["outcomes"][tag] == pair[tag]["outcome"]
            audit_frames(dict(frames=g["frames"],**g["outcome"]), 800)
            m = chess.Move.from_uci(move)
            is_capture = board.is_capture(m)
            king_move = m.from_square == board.king(chess.BLACK)
            board.push(m)
            actual[tag] = dict(capture=is_capture, kingMove=king_move,
                               kingExposed=board.is_attacked_by(chess.WHITE, board.king(chess.BLACK)))
            board.pop()
            for distance in (4, 8, 12):
                pos = row["ply"]+distance
                if pos < len(g["frames"])-1:
                    actual[tag][f"materialPly{distance}"] = board_value(g["frames"][pos]["board"], False)
        assert pair["defense"]["probes"] == pair["native"]["probes"]
        assert [s["workers"] for s in pair["defense"]["snapshot"]] == [s["workers"] for s in pair["native"]["snapshot"]]
        cases.append(dict(index=i, ply=row["ply"], moves=row["moves"], outcomes=row["outcomes"],
                          boards=len(weights), belief=choice["native"]["positions"], actual=actual,
                          meanSacrificed=scores[row["moves"]["native"]][0]-scores[row["moves"]["defense"]][0],
                          robustGain=scores[row["moves"]["defense"]][1]-scores[row["moves"]["native"]][1],
                          nativeProbabilityOfAlternative=choice["native"]["strategy"].get(row["moves"]["defense"],0.),
                          shadowChoices=choice["rules"]["best"]))
    result = parent.summary(rows, plan)
    assert len(rows)==len(plan["origins"]) and result==read(directory/"result.json")
    return dict(result=result, probeCounts=counts, byOpening={k:parent.summary(v,plan) for k,v in groups.items()},
                pairedPointsPerOrigin=(result["defense"]-result["original"])/len(rows), pairs=sorted(cases,key=lambda r:r["index"]))


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))
