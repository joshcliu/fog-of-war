"""Pair opposite seats in the same full move and check material before either decision."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import OUT, compute_slot, read, save
from referee import FowBoard, fow_moves

PROTOCOL = Path(__file__).with_name("material_opportunity_protocol.json")


def material(board):
    return sum(value * (board.pieces_mask(piece, True).bit_count() -
                        board.pieces_mask(piece, False).bit_count())
               for piece, value in enumerate((0, 1, 3, 3, 5, 9)) if value)


def opportunity(board):
    actor = board.turn
    quiet = threat = False
    for move in fow_moves(board):
        board.push(move)
        safe = not board.is_attacked_by(board.turn, board.king(actor))
        attacks = board.is_attacked_by(actor, board.king(board.turn))
        board.pop()
        if safe:
            quiet |= not attacks
            threat |= attacks
            if quiet and threat:
                return True
    return False


def review(game, side):
    board = FowBoard()
    counts = {}
    ever_ahead = False
    pair = []
    for frame in game["frames"][1:]:
        assert frame["ply"] == board.ply() + 1
        level = abs(material(board)) <= 1
        ever_ahead |= not level
        pair.append(opportunity(board) if level else None)
        board.push(board.parse_uci(frame["move"]))
        if len(pair) < 2:
            continue
        if None not in pair:
            greek, other = pair if side == "white" else reversed(pair)
            n = frame["ply"] // 2
            phase = "1-6" if n <= 6 else "7-12" if n <= 12 else "13-24" if n <= 24 else "25+"
            groups = ["level", phase]
            if not ever_ahead:
                groups.append("beforeFirstLead")
            for group in groups:
                total = counts.setdefault(group, Counter())
                total.update(pairs=1, greek=int(greek), field=int(other))
        pair.clear()
    return {"id": game["id"], "side": side, "counts": counts}


def summarize(rows, group):
    sides = [[row["counts"].get(group, {}) for row in rows if row["side"] == side]
             for side in ("white", "black")]
    assert [len(s) for s in sides] == [40, 40]

    def aggregate(samples):
        return [sum(r.get(key, 0) for r in samples) for key in ("pairs", "greek", "field")]

    count, greek, field = aggregate(sides[0] + sides[1])
    rng = random.Random(322110)
    diffs = []
    for _ in range(2000):
        n, a, b = aggregate(rng.choices(sides[0], k=40) + rng.choices(sides[1], k=40))
        if n:
            diffs.append((a-b)/n)
    diffs.sort()
    return dict(pairs=count, greek=greek, field=field, difference=(greek-field)/count if count else None,
                interval=[diffs[int(q*(len(diffs)-1))] for q in (.025, .975)] if diffs else None)


def main():
    archive = ROOT / read(PROTOCOL)["source"]
    refs = {g["id"]: g for g in read(archive/"manifest.json")["games"]}
    old = [r["id"] for r in read(OUT/"v30-hidden-checks.json")["games"]]
    old_ids = set(old)
    metadata = {g["id"]: g for g in read(archive/"selection.json")}
    new = []
    for side in ("white", "black"):
        pool = [i for i, g in metadata.items() if i not in old_ids and
                g[side] == "Greek Gift" and g[side+"Version"] == 30]
        new.extend(sorted(pool, key=lambda i: sha256(("material-opportunity-v1/"+i).encode()).digest())[:40])
    assert len(set(old + new)) == 160
    panels = {}
    for name, ids in (("original", old), ("additional", new)):
        rows = []
        for gid in ids:
            ref = refs[gid]
            path = ROOT / ref["path"]
            assert sha256(path.read_bytes()).hexdigest() == ref["sha256"]
            game = read(path)
            side = "white" if game["white"] == "Greek Gift" else "black"
            assert game[side] == "Greek Gift" and game[side+"Version"] == 30
            assert game["id"] == gid and game["timeControl"] == {"baseSeconds": 180, "incrementSeconds": 2}
            rows.append(review(game, side))
        summary = {group: summarize(rows, group) for group in
                   ("level", "beforeFirstLead", "1-6", "7-12", "13-24", "25+")}
        panels[name] = dict(summary=summary, games=rows)
        print(name, summary["level"], summary["beforeFirstLead"], flush=True)
    save(OUT/"material-opportunities.json", dict(panels=panels, protocolHash=sha256(PROTOCOL.read_bytes()).hexdigest()))


if __name__ == "__main__":
    with compute_slot("Compare material-matched opportunities to threaten the king"):
        main()
