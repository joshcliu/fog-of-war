"""Choose among native search alternatives using a persistent private policy."""
import math


def shortlist(row, history, moves):
    native = row["move"]
    legal = {move.uci(): move for move in moves}
    assert native in legal
    guard = row.get("kingGuard") or {}
    if (row["source"] != "search" or row["error"] or row["guardIncomplete"]
            or guard.get("changed") or not guard.get("completed")
            or any(g["input"] != g["output"] for g in row["guards"])
            or any(move != native for _, move in row["commits"])
            or (guard["endpoint"], guard["digest"]) != (row["endpoint"], row["digest"])):
        return [native]
    enemy_king = "k" if history.white else "K"
    if any(history.tracker.current[m.to_square] == enemy_king for m in moves):
        return [native]
    counts, values = guard["counts"], guard["values"]
    worlds = guard["worlds"]
    support, risk = counts.get(native, (0, 0))
    if worlds <= 0 or support != worlds or not math.isfinite(values.get(native, math.nan)):
        return [native]
    feasible = [m for m in legal if m in values and math.isfinite(values[m])
                and counts.get(m, [0, 0])[0] == worlds and counts[m][1] <= risk
                and values[m] >= values[native] - 0.20]
    return sorted(set([native] + sorted(feasible, key=lambda m: (-values[m], m))[:3]))


def propose(row, history, moves, encoder, policy, option):
    candidates = shortlist(row, history, moves)
    if len(candidates) == 1:
        return row["move"], candidates
    assert 0 <= option < 8
    logits = policy.experts(history.menu(moves, encoder))[:, option]
    scores = {m.uci(): float(v) for m, v in zip(moves, logits, strict=True)}
    assert all(math.isfinite(scores[m]) for m in candidates)
    return min(candidates, key=lambda m: (-scores[m], m != row["move"], m)), candidates
