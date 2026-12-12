"""Fit a frozen observation-contingent opening policy and audit its off-policy coverage."""
from collections import Counter, defaultdict
from pathlib import Path
import gzip
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from uniform_random import ObservationTracker
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import ARCHIVE, PUBLIC
from benchmarks.submission_composition.study import read, save, sha
from research.private_opening import OpeningHistory

PLAN = ROOT/"benchmarks/plans/elite-opening-policies-2026-11-16-v1.json"
NATIVE = ROOT/"results/sketch5-terminal-plan-anchors-2026-11-16-v1"


def events(seat, entries):
    white = seat == "white"
    state = OpeningHistory(white)
    tracker = ObservationTracker(white)
    view = observation(FowBoard(), white)
    for ply, (move, after) in enumerate(entries[:16]):
        tracker.observe(view)
        state.observe(view)
        if (ply % 2 == 0) == white:
            legal = {m.uci():m for m in tracker.legal_moves()}
            assert move in legal
            yield state.key(), ply, move, legal
            state.own_move(move)
            tracker.record_move(legal[move])
        else:
            assert move is None
        view = after


def learn(rows, archive):
    nodes = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    teams = defaultdict(list)
    for rec in rows:
        seat = rec["prefix"]
        team = archive[rec["game"]][seat+"PlayerId"], seat
        points = rec["points"]
        teams[team].append(points)
        for key, _, move, _ in events(seat,rec["events"]):
            nodes[key][move][team].append(points)
    means = {team:sum(v)/len(v) for team,v in teams.items()}
    policy = {}
    for key, actions in nodes.items():
        choices = {}
        for move, teams_here in actions.items():
            count = sum(map(len, teams_here.values()))
            if count < 4 or len(teams_here) < 2:
                continue
            support = sum(min(len(v), 6) for v in teams_here.values())
            delta = sum(min(len(v),6)*(sum(v)/len(v)-means[team]) for team,v in teams_here.items())/(support+12)
            choices[move] = dict(games=count,teams=len(teams_here),support=support,adjustedGain=delta,
                                 points=sum(sum(v) for v in teams_here.values()),score=support*math.exp(2*delta))
        if choices:
            policy[key] = dict(move=min(choices,key=lambda m:(-choices[m]["score"],m)),choices=choices)
    return policy


def consult(policy, seat, entries):
    rows = []
    for key, ply, actual, legal in events(seat,entries):
        candidate = policy.get(key,{}).get("move")
        if candidate is not None and candidate not in legal:
            raise ValueError("Private opening action disagrees with this seat's legal menu")
        rows.append(dict(ply=ply,key=key,actual=actual,choice=candidate))
    return rows


def study():
    p = read(PLAN)
    out = ROOT / p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    manifest = read(PUBLIC/"manifest.json")
    archive = read(ARCHIVE)
    assert archive["bothTop20"] and sha(ARCHIVE)==manifest["sourceManifestSha256"]
    data = PUBLIC/"private-trajectories.jsonl.gz"
    assert sha(data)==manifest["trajectoriesSha256"]
    by_game = {r["id"]:r for r in archive["games"]}
    split = defaultdict(list)
    with gzip.open(data, "rt") as f:
        for line in f:
            r = json.loads(line)
            if r["split"] in ("train","validation"):
                # No events after the opening are needed as features.
                r["events"] = r["events"][:16]
                split[r["split"]].append(r)
    assert {r["group"] for r in split["train"]}.isdisjoint(r["group"] for r in split["validation"])
    tables = learn(split["train"],by_game)
    save(out/"player.json",tables)
    validation = defaultdict(Counter)
    for rec in split["validation"]:
        for r in consult(tables,rec["prefix"],rec["events"]):
            c = validation[r["ply"]]
            c.update(decisions=1,covered=int(r["choice"] is not None),matched=int(r["actual"]==r["choice"]))
    counts = sum(validation.values(),Counter())
    later = sum(v["covered"] for ply,v in validation.items() if ply>=4)
    assert read(NATIVE/"result.json")["completed"]==144
    native=[]; affected=Counter(); changed_later=0
    for g in read(NATIVE/"protocol.json")["games"]:
        side="black" if g["white"] else "white"
        d=NATIVE/g["id"]/"game"
        assert not read(d/"score.json")["failedSide"]
        fs=read(d/"replay.json")["frames"]
        entries=[(f["move"] if (i%2==0)==(side=="white") else None,f[side]) for i,f in enumerate(fs[1:17])]
        # Replay the exact initial observation and verify the seat labels on the wire.
        assert fs[0][side]==observation(FowBoard(),side=="white")
        rows=consult(tables,side,entries)
        changes=[r for r in rows if r["choice"] is not None and r["actual"]!=r["choice"]]
        affected[side]+=bool(changes)
        changed_later+=sum(r["ply"]>=4 for r in changes)
        native.append(dict(game=g["id"],seat=side,rows=rows))
    save(out/"native-coverage.json",native)
    passed=(counts["covered"]>0 and counts["matched"]/counts["covered"]>=.4 and later>=20 and
            sum(affected.values())>=8 and min(affected.values())>=1 and changed_later>=4)
    save(out/"review.json",dict(trainingGames=len(split["train"])//2,validationGames=len(split["validation"])//2,
         nodes=len(tables),validation=validation,totals=counts,laterCoverage=later,nativeGames=144,
         changedGames=affected,changedLater=changed_later,gate=passed,bookSha256=sha(out/"player.json"),
         sources={str(f.relative_to(ROOT)):sha(f) for f in (PLAN,Path(__file__),ROOT/"research/private_opening.py",data,ARCHIVE)}))
    print("nodes",len(tables),"public",counts,"changed games",affected,"later",changed_later,"gate",passed)


if __name__=="__main__":
    with compute_slot("learn and validate elite private opening policies"):study()
