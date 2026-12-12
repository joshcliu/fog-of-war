"""Discover two-move plans from matched timed v7 trajectories and test each decision separately."""
from collections import Counter
from dataclasses import dataclass
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, digest, referee, write
from benchmarks.v7_target_structure import twin_histories
from uniform_random import ObservationTracker


ID = "local-v7-paired-opening-routes-2026-11-27-v1"
PLAN = ROOT / "benchmarks/plans" / (ID + ".json")
OUT = ROOT / "results" / ID
SIDES = ("white", "black")
POINTS = {"1-0": 1., "1/2-1/2": .5, "0-1": 0.}


def register():
    files = [Path(__file__), twin_histories.OUTPUT, Path(twin_histories.__file__),
             ROOT / "vendor/mit-starter/uniform_random.py", Path(referee.__file__),
             ROOT / "dist/fogitos-v7-tactical32.zip"]
    write(PLAN, dict(id=ID, pins={str(f.relative_to(ROOT)): digest(f) for f in files},
        development=list(twin_histories.NAMES[:2]), assessment=twin_histories.NAMES[2],
        sample="Use all 300 twin seed blocks in the release-pinned 180+2 v7 archive. Both executions have the same colors, seeds, and prescribed opening. Start at the first divergent committed move after the prefix, where the entire prior board and both private transcripts still agree. Keep for denominator blocks with no eligible comparison. Wall-clock timing and carried internal search can differ in the two executions. The archive has been used in other studies.",
        policy="At a fixed own turn from 1 through 6, select the first move if it is legal and quiet from our view, native also chose a quiet move, and native completed normal search. On the very next own turn try the second move with the same rules if our first was played. Otherwise take the native decision. A scripted first action never activates the rule. Preserve captures including en passant and promotions. Only own observations, moves, turn count and decision source enter the player.",
        discovery="Generate options from consecutive free, quiet, normally searched moves of the same seat adjacent to a paired divergence in development. For entry credit every eligible pair splitting on the first action, whether the nominated second move was later played or not. In separate follow-up pairs, both executions naturally played the proposed first action and split on whether to play the second. Credit the terminal point difference on each matched pair separately. At least four entry and three follow-up paired origins, both development sources represented overall, with nonnegative gain on each contrast and at least one positive gain. For each seat choose at most one route by the smaller of its two sum-of-differences/(pairs+4), then by their sum, then by number of pairs, then lexically. Freeze before opening the remaining 100 blocks.",
        gate="Report each frozen seat separately. Require at least three entry and three follow-up assessment pairs with strictly positive net terminal differences on both to nominate a whole-game comparison. Positions without a compatible comparison remain explicitly ungraded. The samples for the two decisions differ and their gains cannot be added. A passing route earns a randomized timed comparison of ordinary v7, first move only, and the full contingent pair on fresh starts. No game-strength promotion from archive associations."))


def quiet(view, name):
    m = referee.chess.Move.from_uci(name)
    return (not m.promotion and view[m.to_square] == "-"
            and not (view[m.from_square].lower() == "p" and name[0] != name[2]))


class RoutePlayer:
    """Same private action rule used to determine support in each archived branch."""
    def __init__(self, side, route, first_only=False):
        self.tracker = ObservationTracker(side == "white")
        self.route = route
        self.first_only = first_only
        self.armed = False

    def choose(self, views, turn, native, source):
        for view in views:
            self.tracker.observe(view)
        legal = {m.uci() for m in self.tracker.legal_moves()}
        if native not in legal:
            raise ValueError("native action absent from private menu")
        selected = native
        if self.route:
            start, first, second = self.route
            wanted = first if turn == start else (
                second if self.armed and turn == start+1 and not self.first_only else None)
            active = (source == "search" and wanted in legal and quiet(views[-1], wanted)
                      and quiet(views[-1], native))
            if active:
                selected = wanted
            if turn == start:
                self.armed = active
        self.tracker.record_move(referee.chess.Move.from_uci(selected))
        return selected


@dataclass
class Decision:
    native: str
    views: tuple
    source: str

    @property
    def eligible(self):
        return self.source == "search" and quiet(self.views[-1], self.native)


def load(block, pins, color):
    folder = ROOT / "results" / block["source"] / "direct" / f'direct-v7-{block["seed"]}-v7-{color}'
    spec_path, replay = folder / "spec.json", folder / "replay.json.gz"
    side = (block["firstDivergence"] - 1) % 2
    trace = folder / (SIDES[side] + ".jsonl.gz")
    for f in (spec_path, replay, trace):
        assert digest(f) == pins[str(f.relative_to(ROOT))]
    spec = json.loads(spec_path.read_bytes())
    with gzip.open(replay, "rt") as f:
        game = json.load(f)
    assert game["white"] == game["black"] == spec["arm"] == spec["opponent"] == "v7"
    assert game["timeControl"] == {"baseSeconds":180,"incrementSeconds":2}
    assert game["result"] == block["results"][SIDES.index(color)]
    assert game["reason"] == block["reasons"][SIDES.index(color)] and not game.get("failedSide")
    frames = game["frames"]
    assert [f["move"] for f in frames[1:len(spec["opening"])+1]] == spec["opening"]
    turns = []
    with gzip.open(trace, "rt") as f:
        for i, raw in enumerate(f):
            if i >= 7:
                break
            row = json.loads(raw)
            ply = i*2 + side
            assert row["move"] == frames[ply+1]["move"] and row["decision"] == i+1
            views = tuple(frame[SIDES[side]] for frame in frames[max(0,ply-1):ply+1])
            turns.append(Decision(row["move"], views, row["decisionSource"]))
    pts = POINTS[game["result"]]
    return spec, frames, turns, (pts if side == 0 else 1-pts)


def comparisons(block, pins):
    ply = block["firstDivergence"]
    if ply is None or ply > 14:
        return None
    pair = [load(block, pins, c) for c in SIDES]
    (s0, f0, t0, p0), (s1, f1, t1, p1) = pair
    assert all(s0[k] == s1[k] for k in ("opening","whiteSeed","blackSeed"))
    assert all(all(a[k] == b[k] for k in ("board","white","black","move"))
               for a,b in zip(f0[:ply], f1[:ply], strict=True))
    assert f0[ply]["move"] != f1[ply]["move"] and ply > len(s0["opening"])
    turn = (ply+1)//2
    if min(len(t0), len(t1)) < turn or not all(ts[turn-1].eligible for ts in (t0,t1)):
        return None
    assert t0[turn-1].views == t1[turn-1].views
    return dict(seed=block["seed"], source=block["source"], turn=turn, seat=SIDES[(ply-1)%2],
                branches=(t0,t1), points=(p0,p1), opening=s0["opening"])


def candidates(records):
    routes = set()
    for r in records:
        for branch in r["branches"]:
            for turn in (r["turn"]-1,r["turn"]):
                if 1 <= turn <= 6 and turn < len(branch):
                    first,second = branch[turn-1:turn+1]
                    if first.eligible and second.eligible:
                        routes.add((r["seat"], turn, first.native, second.native))
    return sorted(routes)


def grade(route, records):
    seat,start,first,second = route
    rows = {"entry":[], "follow":[]}
    for r in records:
        turn = r["turn"]
        if seat != r["seat"] or turn not in (start,start+1):
            continue
        a,b = r["branches"]
        follow = turn == start+1
        if follow and not all(ts[start-1].eligible and ts[start-1].native == first for ts in (a,b)):
            continue
        wanted = second if follow else first
        matches = [i for i,ts in enumerate((a,b)) if ts[turn-1].native == wanted]
        if not matches:
            continue
        selected, = matches
        for branch in (a,b):
            player = RoutePlayer(seat,(start,first,second))
            for i, t in enumerate(branch[:turn],1):
                picked = player.choose(t.views, i, t.native, t.source)
                if picked != (wanted if i == turn else t.native):
                    raise ValueError("archived contrast disagrees with private rule")
        pts,other = r["points"][selected],r["points"][1-selected]
        rows["follow" if follow else "entry"].append(dict(source=r["source"],seed=r["seed"],
            opening=r["opening"], selected=pts, other=other,
            alternative=(b,a)[selected][turn-1].native))
    return rows


def stats(rows):
    return {k:dict(n=len(v), selected=sum(r["selected"] for r in v), other=sum(r["other"] for r in v),
                   difference=sum(r["selected"]-r["other"] for r in v)) for k,v in rows.items()}


def run():
    plan = json.loads(PLAN.read_bytes())
    assert all(digest(ROOT/k)==v for k,v in plan["pins"].items())
    roster = json.loads(twin_histories.OUTPUT.read_bytes())
    assert roster["release"] == digest(ROOT/"dist/fogitos-v7-tactical32.zip")
    OUT.mkdir(exist_ok=False)
    def collect(names):
        blocks = [b for b in roster["blocks"] if b["source"] in names]
        assert len(blocks)==100*len(names)
        return [r for b in blocks if (r:=comparisons(b,roster["pins"])) is not None]
    development = collect(plan["development"])
    all_routes = []
    best = {}
    support = Counter()
    for route in candidates(development):
        rows = grade(route, development)
        s = stats(rows)
        entry,follow = (s[k] for k in ("entry","follow"))
        adequate = (entry["n"]>=4 and follow["n"]>=3 and
                    len({r["source"] for values in rows.values() for r in values}) == 2)
        gains = [v["difference"]/(v["n"]+4) for v in (entry,follow)]
        eligible = adequate and min(gains)>=0 and max(gains)>0
        all_routes.append(dict(route=route,development=s,adequate=adequate,eligible=eligible))
        if adequate:
            support[route[0]] += 1
        if eligible:
            rank=(min(gains),sum(gains),entry["n"]+follow["n"])
            if route[0] not in best or rank > best[route[0]][0]:
                best[route[0]]=(rank,route)
    frozen = {seat:(best[seat][1] if seat in best else None) for seat in SIDES}
    write(OUT/"discovery.json",dict(blocks=200,eligibleOrigins=len(development),options=all_routes,
                                   adequatelyPaired=dict(support)))
    write(OUT/"policy.json",frozen)
    seal=digest(OUT/"policy.json")
    assessment=collect([plan["assessment"]])
    grades={}
    for seat,route in frozen.items():
        if route is None:
            continue
        rows=grade(route,assessment)
        s=stats(rows)
        grades[seat]=dict(route=route,stats=s,rows=rows,
                          qualifies=all(v["n"]>=3 and v["difference"]>0 for v in s.values()))
    assert digest(OUT/"policy.json")==seal
    write(OUT/"result.json",dict(protocol=digest(PLAN),policy=seal,assessmentBlocks=100,
          eligibleAssessmentOrigins=len(assessment),grades=grades,
          qualifies=any(v["qualifies"] for v in grades.values())))


if __name__ == "__main__":
    if sys.argv[1:] == ["register"]:
        register()
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit("Use register or no arguments")
