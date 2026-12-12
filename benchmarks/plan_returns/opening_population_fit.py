"""Fit team-specific contingent policies from frozen, split private opening transcripts."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.elite_openings import consult, events
from benchmarks.plan_returns.filter_fit import ARCHIVE, PUBLIC
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT / "benchmarks/plans/opening-population-learning-2026-11-16-v1.json"


def study():
    spec = read(PLAN)
    out = ROOT / spec["output"]
    out.mkdir(exist_ok=False)
    save(out / "protocol.json", spec)
    manifest = read(PUBLIC / "manifest.json")
    archive = read(ARCHIVE)
    data = PUBLIC / "private-trajectories.jsonl.gz"
    board = ARCHIVE.parent / "leaderboard.json"
    assert archive["bothTop20"] and archive["activeVersionsOnly"]
    assert sha(data) == manifest["trajectoriesSha256"] and sha(ARCHIVE) == manifest["sourceManifestSha256"]
    teams = read(board)["players"][:3]
    assert [(r["name"],r["activeVersion"]) for r in teams] == [
        ("Greek Gift",28),("Farsight",31),("Strongly Invisible",41)]
    source = {g["id"]:g for g in archive["games"]}
    ranks = {r["id"]:i for i,r in enumerate(teams)}
    support = [defaultdict(lambda:defaultdict(set)) for team in teams]
    games = [set() for team in teams]
    groups = defaultdict(set)
    key_sides = {}
    validation = []
    with gzip.open(data, "rt") as stream:
        for line in stream:
            rec = json.loads(line)
            split = rec["split"]
            if split not in ("train","validation"):
                continue
            groups[split].add(rec["group"])
            seat, game = rec["prefix"], rec["game"]
            meta = source[game]
            idx = ranks.get(meta[seat+"PlayerId"])
            if idx is not None:
                assert meta[seat+"Version"] == teams[idx]["activeVersion"]
            if split == "validation":
                validation.append((seat, rec["events"][:16], idx))
            elif idx is not None:
                games[idx].add(game)
                for key, ply, move, _ in events(seat,rec["events"]):
                    assert key_sides.setdefault(key,seat) == seat
                    support[idx][key][move].add(game)
    assert groups["train"].isdisjoint(groups["validation"])
    policies, summaries = [], []
    for i,team in enumerate(teams):
        policy = {}
        for key,moves in support[i].items():
            modal = min(moves, key=lambda m:(-len(moves[m]),m))
            if len(moves[modal]) >= 3:
                policy[key] = dict(move=modal, games=len(moves[modal]))
        path = out / f"rank-{i+1}.json"
        save(path,policy)
        policies.append(policy)
        covered = set()
        later = set()
        matching = Counter()
        for seat,entries,idx in validation:
            for node in consult(policy,seat,entries):
                if node["choice"] is None:
                    continue
                covered.add(node["key"])
                if node["ply"] >= 4:
                    later.add(node["key"])
                if idx == i:
                    matching["count"] += 1
                    matching["matches"] += node["actual"] == node["choice"]
        summaries.append(dict(rank=i+1,name=team["name"],version=team["activeVersion"],
                trainingGames=len(games[i]),keys=len(policy),coveredValidationKeys=len(covered),
                laterValidationKeys=len(later),ownValidation=matching,tableHash=sha(path),
                passed=len(games[i])>=36 and len(policy)>=15 and len(later)>=8))
    different = {side:{} for side in ("white","black")}
    for key,side in key_sides.items():
        moves = {str(i+1):policy[key]["move"] for i,policy in enumerate(policies) if key in policy}
        if len(set(moves.values()))>=2:
            different[side][key]=moves
    save(out / "policy-disagreements.json",different)
    counts = {side:len(keys) for side,keys in different.items()}
    passed = all(r["passed"] for r in summaries) and min(counts.values())>=2
    review = dict(specialists=summaries, sharedDisagreements=counts,passed=passed,
                  families={k:len(v) for k,v in groups.items()},
                  hashes={str(f.relative_to(ROOT)):sha(f) for f in
                    (Path(__file__),PLAN,data,board,ARCHIVE,ROOT/"benchmarks/plan_returns/elite_openings.py",
                     ROOT/"research/private_opening.py")})
    save(out/"coverage.json",review)
    print(json.dumps(dict(specialists=summaries,disagreements=counts,passed=passed)))


if __name__ == "__main__":
    with compute_slot("fit and audit three private contingent opening specialists"):
        study()
