"""Describe how the opening interventions changed the same complete starts."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from statistics import mean, median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import sha, save
from benchmarks.rc1_repertoire.routes import material
from benchmarks.v5_deadline_reserve.study import read

STUDY = ROOT / "results/sketch5-v6-opening-plans-2026-11-19-v1"
LOCAL = ROOT / "results/local-v6-opening-plans-2026-11-19-v1"
LANDMARK = 24


def describe(folder):
    row = read(folder / "game.json")
    with gzip.open(folder / "replay.json.gz", "rt") as stream:
        game = json.load(stream)
    with gzip.open(folder / "black.jsonl.gz", "rt") as stream:
        trace = [json.loads(line) for line in stream]
    frames = game["frames"]
    board = referee.FowBoard()
    hidden_by = set()
    castles = {}
    first_threat = None
    for index, frame in enumerate(frames[1:LANDMARK + 1], 1):
        mover = board.turn
        side = "white" if mover else "black"
        other = "black" if mover else "white"
        move = board.parse_uci(frame["move"])
        if board.is_castling(move):
            castles[side] = index
        board.push(move)
        sources = board.attackers(mover, board.king(not mover))
        own_unsafe = board.is_attacked_by(not mover, board.king(mover))
        if sources and not own_unsafe:
            concealed = all(frame[other][sq] == "?" for sq in sources)
            if first_threat is None:
                first_threat = dict(ply=index, attacker=side, concealed=concealed)
            if concealed:
                hidden_by.add(side)
    handoff = trace[2] if len(trace) > 2 and len(frames) > 6 else {}
    if handoff:
        assert handoff["move"] == frames[6]["move"]
    pts = {"1-0": 0, "0-1": 1, "1/2-1/2": .5}[game["result"]]
    assert pts == row["points"]
    return dict(id=folder.name, opponent=row["opponent"], seed=row["seed"], arm=row["arm"], points=pts,
                failure=row["failedSide"], plies=len(frames)-1, reason=game["reason"],
                firstThreat=first_threat, hiddenBy=sorted(hidden_by), castled=castles,
                handoff={k:handoff.get(k) for k in ("positions", "rootWorlds", "iterations", "decisionSource")},
                blackMaterial={str(i):material(frames[i]) for i in (4,8,16,24) if i<len(frames)},
                changed=[i+1 for i,m in enumerate(row.get("opening", ())) if m["chosen"] != m["openingNative"]],
                replaySha256=sha(folder / "replay.json.gz"))


def summarize(pairs, arm):
    rows = [g[arm] for g in pairs]
    counts = Counter()
    for group, row in zip(pairs, rows, strict=True):
        diff = row["points"] - group["reserve"]["points"]
        counts["better" if diff>0 else "worse" if diff<0 else "tied"] += 1
    handoff = {}
    for key in ("positions", "rootWorlds", "iterations"):
        values = [r["handoff"][key] for r in rows if r["handoff"][key] is not None]
        handoff[key] = {"observed":len(values), "median":median(values) if values else None}
    paired_material = {}
    for ply in ("4","8","16","24"):
        values = [g[arm]["blackMaterial"][ply] - g["reserve"]["blackMaterial"][ply] for g in pairs
                  if all(ply in g[a]["blackMaterial"] for a in (arm, "reserve"))]
        paired_material[ply] = {"reachedByBoth":len(values), "meanDifference":mean(values) if values else None}
    return dict(played=len(rows), points=sum(r["points"] for r in rows), changesFromNative=counts,
                finishedBeforePly24=sum(r["plies"]<24 for r in rows),
                changedFirstOrSecond=sum(bool(r["changed"]) for r in rows),
                blackCastledBy24=sum("black" in r["castled"] for r in rows),
                blackHiddenThreatBy24=sum("black" in r["hiddenBy"] for r in rows),
                whiteHiddenThreatBy24=sum("white" in r["hiddenBy"] for r in rows),
                firstThreatBy24=Counter(r["firstThreat"]["attacker"] if r["firstThreat"] else "none" for r in rows),
                thirdBlackDecision=handoff, survivingPairedMaterial=paired_material)


def main():
    # Limit this report to whole training triples in the independently audited snapshot.
    audits = LOCAL.glob("audit-*.json")
    audit_path = max(audits, key=lambda p:int(p.stem.split("-")[1]))
    audit = read(audit_path)
    groups = defaultdict(dict)
    for path, digest, replay_digest, lane in audit["games"]:
        folder = ROOT / Path(path).parent
        if folder.parent.name != "train":
            continue
        row = read(folder / "game.json")
        assert sha(folder / "game.json") == digest and sha(folder / "replay.json.gz") == replay_digest
        groups[row["opponent"],row["seed"]][row["arm"]] = folder
    full = [{a:describe(d) for a,d in g.items()} for key,g in sorted(groups.items())
            if set(g)=={"reserve","caro","fianchetto"}]
    assert len(full) == audit["stages"]["train"]["completedMatchedStarts"]
    by_arm = {arm:summarize(full,arm) for arm in ("reserve","caro","fianchetto")}
    for arm,stats in by_arm.items():
        assert stats["points"] == audit["stages"]["train"]["matchedPoints"].get(arm,0)
    out = LOCAL / f"routes-{len(full)}.json"
    payload = dict(fullTriples=full, arms=by_arm, throughPly=LANDMARK, source=sha(Path(__file__)))
    if out.exists():
        assert read(out) == json.loads(json.dumps(payload))
    else:
        save(out,payload)
    print(json.dumps(by_arm))


if __name__ == "__main__":
    with compute_slot("Opening trajectories on matched complete games"):
        main()
