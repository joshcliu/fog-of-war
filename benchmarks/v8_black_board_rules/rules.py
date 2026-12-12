"""Price a single private move across native search worlds."""
import math


def price(panel):
    weights, values, moves = panel["weights"], panel["values"], panel["moves"]
    assert len(weights) == len(values) and moves == sorted(set(moves))
    assert all(w > 0 for w in weights) and math.isclose(sum(weights), 1, abs_tol=1e-10)
    assert all(len(row) == len(moves) and all(-1.000001 <= x <= 1.000001 for x in row) for row in values)
    board_best = [max(row) for row in values]
    scores = {k: {} for k in ("mean", "robust", "lower_quarter", "median", "regret")}
    for j, move in enumerate(moves):
        column = [row[j] for row in values]
        ordered = sorted(zip(column, weights))
        mean = sum(v*w for v, w in ordered)
        # Shift at most .10 mass from the best outcomes to the worst supported board.
        remain = .10
        robust = mean
        for v, w in reversed(ordered):
            shifted = min(remain, w)
            robust -= shifted * (v - ordered[0][0])
            remain -= shifted
            if remain <= 0:
                break
        cumulative = tail = 0.
        median = ordered[-1][0]
        for v, w in ordered:
            tail += v * min(w, max(0., .25 - cumulative))
            cumulative += w
            if cumulative >= .5:
                median = v
                break
        scores["mean"][move] = mean
        scores["robust"][move] = robust
        scores["lower_quarter"][move] = tail / .25
        scores["median"][move] = median
        scores["regret"][move] = -max(best - v for v, best in zip(column, board_best))
    winners = {rule: max(moves, key=by_move.get) for rule, by_move in scores.items()}
    if "uncappedStrategy" in panel:
        check = sum(p * scores["mean"][move] for p, move in zip(panel["uncappedStrategy"], moves, strict=True))
        assert math.isclose(check, panel["nativeExpectedValue"], abs_tol=1e-8), (check, panel["nativeExpectedValue"])
    return {"best": winners, "scores": scores, "effectiveBoards": 1/sum(w*w for w in weights)}


def contracts():
    p = {"moves": ["a", "b"], "weights": [.9, .1], "values": [[.25, 0], [-1, 0]]}
    r = price(p)
    assert r["best"]["mean"] == r["best"]["median"] == "a"
    assert r["best"]["lower_quarter"] == r["best"]["regret"] == "b"
    assert math.isclose(r["scores"]["mean"]["a"], .125)
    assert abs(r["scores"]["robust"]["a"]) < 1e-12
    assert math.isclose(r["scores"]["lower_quarter"]["a"], -.25)
    p["weights"] = [.85, .15]
    assert price(p)["best"]["robust"] == "b" and price(p)["best"]["mean"] == "a"
