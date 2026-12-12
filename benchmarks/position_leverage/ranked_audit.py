"""Recompute accepted attack certificates independently after each terminal game."""
from benchmarks.position_leverage.hidden_defenses import examine, offers
from hashlib import sha256


def decision_auditor(original):
    def audit(row, view, side):
        trace = row.get("hiddenAttack")
        if trace is None:
            return original(row, view, side)
        native = trace["original"]
        proposal = dict(row, move=native)
        original(proposal, view, side)
        assert row["move"] == trace["chosen"]
        assert trace["applied"] == (row["move"] != native)
        assert (trace["endpoint"], trace["digest"]) == (row["endpoint"], row["digest"])
        assert trace["status"] in {"ineligible", "completed", "deadline", "certified"}
        assert 0 <= trace["allowance"] <= .050001
        if trace["status"] != "certified":
            assert trace["pair"] is None and not trace["applied"]
            return
        from referee import FowBoard, fow_moves
        pair = tuple(trace["pair"])
        values = row["kingGuard"]["values"]
        expected = native if native in pair else min(pair, key=lambda m: (-values[m], m))
        assert row["move"] == expected and len(set(pair)) == 2 and set(pair) <= set(offers(proposal))
        roots = sorted(set(row["roots"]), key=lambda f: sha256(("mixed-king-defense-v1|"+f).encode()).digest())
        assert 4 <= len(roots) <= 32
        legal = {a.uci() for a in fow_moves(FowBoard(roots[0]))}
        support = [bool(examine(f, view, legal, pair).get(pair, {}).get("gain")) for f in roots]
        assert any(support[:4]) and 4*sum(support) >= len(roots)
    return audit
