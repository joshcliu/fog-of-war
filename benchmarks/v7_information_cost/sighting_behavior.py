"""Audit newly visible favorable captures in an older, disjoint Greek Gift cohort."""
import json
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from benchmarks.public_policy.private_stream import chess, export_actor
from benchmarks.v7_information_cost import queen_location as data
from benchmarks.v7_information_cost.audit_sighting_response import private_targets
from benchmarks.v7_information_cost import visible_offers

OUT = data.ROOT/"results/local-v7-sighting-response-behavior-2026-11-22-v1"
DESIGN = dict(version=30, firstPerSeatGame=True, source="All cached v30 games. The original offers sample used v33.",
    measure="For each seat take the first legal menu with a modeled favorable newly visible capture. Seal moves from that side's two observations and legal moves, then compare to its played action and uniform legal selection. No strength score. No fitting. Report both colors, each responder and unique games. Check agreement with the referee after labeling.")


def inspect(ref):
    path=data.ROOT/ref["path"]
    assert sha256(path.read_bytes()).hexdigest()==ref["sha256"]
    g=data.decode(path)
    assert g["id"]==ref["id"]
    case=[]
    for side in ("white","black"):
        white=side=="white"
        for row in export_actor(g,side):
            v=row["features"]
            ply=v["ply"]
            if not ply: continue
            legal=[chess.Move.from_uci(m) for m in v["legal"]]
            choices=private_targets(g["frames"][ply-1][side],v["view"],legal,white)
            if not choices: continue
            observed=row["target"]
            oracle=visible_offers.archive.FowBoard()
            for f in g["frames"][1:ply+1]:
                oracle.push_uci(f["move"])
            assert set(v["legal"])=={m.uci() for m in visible_offers.archive.fow_moves(oracle)}
            assert visible_offers.archive.observation(oracle,white)==v["view"]
            case.append(dict(game=g["id"],side=side,team=g[side],panel="Greek Gift" if g[side]=="Greek Gift" else "other",
                             ply=ply, choices=sorted(choices), actual=observed, uniform=len(choices)/len(legal)))
            break
    return case


def run():
    OUT.mkdir()
    data.save(OUT/"design.json",DESIGN)
    parents=data.CACHE.parent
    selected=json.loads((parents/"selection.json").read_bytes())
    refs={r["id"]:r for r in json.loads(data.CACHE.read_bytes())["games"]}
    roster=[refs[r["id"]] for r in selected if r[("white" if r["white"]=="Greek Gift" else "black")+"Version"]==30]
    data.save(OUT/"roster.json",roster)
    with ProcessPoolExecutor(max_workers=3) as workers:
        events=[r for game in workers.map(inspect,roster,chunksize=4) for r in game]
    data.save(OUT/"events.json",events)
    panels={}
    for panel in ("Greek Gift","other"):
        rows=[r for r in events if r["panel"]==panel]
        panels[panel]=dict(gamesWithOffer=len(rows),tookSuggested=sum(r["actual"] in r["choices"] for r in rows),
                           uniformExpected=sum(r["uniform"] for r in rows),
                           byColor={s:[sum(r["actual"] in r["choices"] for r in rows if r["side"]==s),
                                       sum(r["side"]==s for r in rows)] for s in ("white","black")})
    data.save(OUT/"result.json",dict(games=len(roster),panels=panels))
    print(panels)


if __name__=="__main__":
    with data.compute_slot("Audit opponent responses on older Greek Gift games"):
        run()
