"""Measure what players do the first time an already visible capture becomes playable."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from statistics import mean
import json

from benchmarks.public_policy.private_stream import chess, export_actor
from benchmarks.v7_information_cost import order_all_worlds as forks, queen_location as data
from benchmarks.v7_information_cost.audit_sighting_response import VALUES
from benchmarks.v7_information_cost.visible_offers import archive

OUT = data.ROOT / "results/local-v7-first-actionable-2026-11-22-v1"
DESIGN = dict(question="Does a visible target that first became cheaply capturable between two of the opponent's decisions attract a reply even when the target did not newly appear on our own last move?",
              cohorts=[27, 29], enrollment="All cached Greek Gift games of the two specified versions against month-archive top-30 rivals. Both seats. Use the earliest opportunity per category and game-seat. The nine-board knight example is a unit check only.",
              inputs="Previous private legal menu and view at the responder's last DECISION; their observation immediately before the most recent opponent action; current private menu and view. No truth in classification. Target identity is square and visible piece symbol. A cheap capture gains at least three material units over its attacker. Ignore promotions and positions allowing a king capture.",
              categories="At the current decision retain all captures tied for best immediate material spread. Old opportunity means a current target also had any qualifying capture at the last decision. First actionable on an already seen target means it was visible at that square immediately before the opponent's latest move but there was no prior qualifying capture of that target. Newly seen means the target's square did not show that piece immediately before the opponent's move and it had no qualifying capture at the previous decision. Skip mixed-category menus.",
              gate="Before any playing test require at least 30 distinct games with first-actionable already-visible captures in EACH version, observed capture acceptance at least 70% and 20 percentage points above uniform in EACH version. Also report same-opportunity continuations separately and break out responding teams. The acceptance comparison is diagnostic and does not imply better play or justify a .70 solver mixture.")


def menu(view, legal, white):
    enemy = "pnbrqk" if white else "PNBRQK"
    own = "PNBRQK" if white else "pnbrqk"
    moves = [chess.Move.from_uci(u) for u in legal]
    if any(view[m.to_square] == enemy[-1] for m in moves):
        return {}, True
    out = {}
    for m in moves:
        target, attacker = view[m.to_square], view[m.from_square]
        if target in enemy and attacker in own and not m.promotion:
            gain = VALUES[target.lower()] - VALUES[attacker.lower()]
            if gain >= 3:
                out[m.uci()] = ((m.to_square, target), gain)
    return out, False


def enroll(game, side):
    previous = None
    cases = {}
    for row in export_actor(game, side):
        f = row["features"]
        offers, king = menu(f["view"], f["legal"], side == "white")
        if previous is not None and offers and not king:
            before = game["frames"][f["ply"]-1][side]
            peak = max(value for _,value in offers.values())
            best = {m:target for m,(target,value) in offers.items() if value == peak}
            groups = {"old opportunity" if target in previous else
                      "first actionable" if before[target[0]] == target[1] else "newly seen"
                      for target in best.values()}
            if len(groups) == 1:
                group, = groups
                if group not in cases:
                    cases[group] = dict(ply=f["ply"], side=side, group=group, predicted=sorted(best),
                                        reply=row["target"], accepted=row["target"] in best,
                                        uniform=len(best)/len(f["legal"]), legal=f["legal"])
        previous = {target for target,_ in offers.values()}
    return cases


def inspect(spec):
    path = data.ROOT/spec["path"]
    assert sha256(path.read_bytes()).hexdigest() == spec["sha256"]
    game = data.decode(path)
    assert game["id"] == spec["id"]
    events = [dict(game=game["id"], version=spec["version"], team=game[side], **case)
              for side in ("white","black") for case in enroll(game,side).values()]
    by_ply = {r["ply"]:r for r in events}
    board = archive.FowBoard()
    for ply, frame in enumerate(game["frames"][:-1]):
        if ply in by_ply:
            rec = by_ply[ply]
            assert archive.observation(board, board.turn) == frame[rec["side"]]
            assert set(rec.pop("legal")) == {m.uci() for m in archive.fow_moves(board)}
        if ply >= max(by_ply, default=-1):
            break
        board.push_uci(game["frames"][ply+1]["move"])
    return events


def stats(events):
    return dict(seats=len(events), games=len({r["game"] for r in events}),
                takes=sum(r["accepted"] for r in events),
                rate=mean(r["accepted"] for r in events) if events else None,
                uniform=mean(r["uniform"] for r in events) if events else None)


def run():
    OUT.mkdir()
    data.save(OUT/"design.json",DESIGN)
    archive_by_id = {r["id"]:r for r in json.loads(data.CACHE.read_bytes())["games"]}
    roster = []
    for r in json.loads((data.CACHE.parent/"selection.json").read_bytes()):
        v = r[("white" if r["white"]=="Greek Gift" else "black")+"Version"]
        if v in DESIGN["cohorts"]:
            roster.append(dict(**archive_by_id[r["id"]], version=v))
    assert len(roster) == len({r["id"] for r in roster})
    data.save(OUT/"roster.json",roster)
    example = forks.OUT/"forks/01-2728051001/b8c6.json.gz"
    demo = enroll(data.decode(example),"white")
    # The first White decision after ...Nc6 sees the same queen seen after Nc3.
    witness = demo["first actionable"]
    assert witness["ply"] == 8 and witness["reply"] == "c3d5" and witness["accepted"]
    with ProcessPoolExecutor(max_workers=3) as workers:
        events = [e for chunk in workers.map(inspect,roster,chunksize=6) for e in chunk]
    data.save(OUT/"events.json",events)
    panels = {}
    for v in DESIGN["cohorts"]:
        cohort = [e for e in events if e["version"] == v]
        panels[v] = {g:{p:stats([e for e in cohort if e["group"] == g and
                                 (p == "all" or (p == "Greek Gift") == (e["team"] == "Greek Gift"))])
                        for p in ("all","Greek Gift","rivals")}
                     for g in ("first actionable","old opportunity","newly seen")}
    qualified = all((s:=panels[v]["first actionable"]["all"])["games"]>=30 and s["rate"]>=.70
                    and s["rate"]-s["uniform"]>=.20 for v in DESIGN["cohorts"])
    data.save(OUT/"result.json", dict(archive=Counter(r["version"] for r in roster), panels=panels, passes=qualified,
                                     developmentExample={k:v for k,v in witness.items() if k!="legal"}))
    print({k:panels[k]["first actionable"]["all"] for k in panels}, "passes",qualified)


if __name__ == "__main__":
    with data.compute_slot("Measure newly actionable private captures in two frozen arena cohorts"):
        run()
