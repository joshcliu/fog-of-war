"""Gather missing current-version castling openings without reading player choices or scores."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import sys
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.collect_v2 import BASE, Client, eligible, validate
from benchmarks.v6_opening_plans.castling import first_opportunity, grade, predict, read, save, sha

PROTOCOL = ROOT / "benchmarks/plans/local-v6-elite-castling-enrollment-2026-11-19.json"


def collect(p, original, initial):
    root = ROOT / p["public"]
    (root / "replays").mkdir(parents=True, exist_ok=True)
    if (root / "manifest.json").exists():
        return read(root / "manifest.json")
    original_teams = read(ROOT / original["ranking"])["players"][:5]
    occupied = Counter((c["team"], c["side"]) for c in initial)
    with (ROOT / "data/.public-replay-collection.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        latest = root / "standings.json"
        if not latest.exists():
            request = Request(BASE + "/api/leaderboard", headers={"User-Agent":"Fogitos-public-research/1.0"})
            with urlopen(request, timeout=30) as response:
                latest.write_bytes(response.read())
        teams = {t["id"]:t for t in read(latest)["players"][:20]}
        client = Client(root)
        client.last = time.monotonic()
        records = {}
        for t in original_teams:
            if t["id"] not in teams or t["activeVersion"] != teams[t["id"]]["activeVersion"]:
                continue
            for side in ("white", "black"):
                if occupied[t["name"], side] == 3:
                    continue
                count = 0
                cursor = None
                for index in range(2):
                    query = {side:f"{t['name']} v{t['activeVersion']}", "colors":"fixed",
                             "sort":"played", "order":"desc", "limit":100}
                    if cursor:
                        query["cursor"] = cursor
                    page = root / f"{t['id']}-{side}-{index}.json"
                    if not page.exists():
                        page.write_bytes(client.get("/api/games", **query))
                    meta = read(page)
                    for g in meta["games"]:
                        assert g[side + "PlayerId"] == t["id"]
                        if not eligible(g, teams) or "Fogitos" in (g["white"], g["black"]):
                            continue
                        gid = g["id"]
                        assert re.fullmatch("[a-z0-9]+", gid)
                        if gid not in records:
                            dest = root / "replays" / (gid + ".json")
                            cached = next(iter(sorted((ROOT / "data").glob("public-top20-*/replays/" + dest.name))), None)
                            data = cached.read_bytes() if cached else client.get("/api/games/" + gid)
                            validate(json.loads(data), g, teams)
                            if not dest.exists():
                                with dest.open("xb") as stream:
                                    stream.write(data)
                            assert sha(dest) == sha256(data).hexdigest()
                            records[gid] = dict(id=gid,path=str(dest.relative_to(ROOT)),sha256=sha(dest),
                                                white=g["whitePlayerId"],black=g["blackPlayerId"])
                        count += 1
                        if count == p["perCellGameLimit"]:
                            break
                    cursor = meta.get("nextCursor")
                    if count == p["perCellGameLimit"] or not cursor:
                        break
        manifest = dict(games=list(records.values()), bothTop20=True, activeVersionsOnly=True,
                        ranking=sha(latest), protocol=sha(PROTOCOL))
        save(root / "manifest.json", manifest)
    return manifest


def extension(p, original, initial, manifest):
    counts = Counter((c["team"], c["side"]) for c in initial)
    used = {r["id"] for r in initial}
    families = {r["opening"] for r in initial}
    allocation = []
    # Retain the original hash scheme. An actor previously ineligible is never replaced.
    for t in read(ROOT / original["ranking"])["players"][:5]:
        for side in ("white","black"):
            key = (t["name"], side)
            if counts[key] < 3:
                order = lambda row: sha256(f"{original['id']}/{t['id']}/{side}/{row['id']}".encode()).hexdigest()
                available = sorted((r for r in manifest["games"] if r[side] == t["id"]), key=order)
                allocation.append((t, side, iter(available)))
    added = []
    for _ in range(3):
        for t, side, available in allocation:
            key = (t["name"], side)
            if counts[key] == 3:
                continue
            for row in available:
                if row["id"] in used:
                    continue
                g = read(ROOT / row["path"])
                if g[side+"Version"] != t["activeVersion"] or g["timeControl"] != {"baseSeconds":180,"incrementSeconds":2}:
                    continue
                opportunity = first_opportunity(g["frames"], side)
                if not opportunity or opportunity[0] < 8:
                    continue
                family = " ".join(f["move"] for f in g["frames"][1:9])
                if family in families:
                    continue
                ply, castles, menu = opportunity
                seed = int(sha256(f"{original['id']}/{row['id']}/native".encode()).hexdigest()[:8],16)
                added.append(dict(id=row["id"],path=row["path"],sha256=row["sha256"],team=t["name"],
                                  version=t["activeVersion"],side=side,opening=family,ply=ply,castles=castles,menu=menu,seed=seed))
                used.add(row["id"])
                families.add(family)
                counts[key] += 1
                break
    return added


def evaluate(p, original, added, out):
    prior = (ROOT / p["firstSample"]).parent
    build = read(ROOT / original["workerStudy"] / "build.json")
    assert sha(prior / "brain") == build["binary"]
    shutil.copy2(prior / "brain", out / "brain")
    with ThreadPoolExecutor(original["lanes"]) as pool:
        predictions = list(pool.map(lambda case: predict(case, original, out), added))
    new = [grade(c, r) for c,r in zip(added,predictions,strict=True)]
    save(out / "additional-games.json", new)
    rows = read(prior / "games.json") + new
    assert len(rows) == len({row["id"] for row in rows})
    teams = {}
    for r in rows:
        if "v6" in r:
            k = ("elite" if r["elite"]["castle"] else "") + ("v6" if r["v6"]["castle"] else "")
            teams.setdefault(r["team"], Counter())[k or "neither"] += 1
    totals = sum(teams.values(), Counter())
    delta = totals["elite"] - totals["v6"]
    agree = sum((t["elite"] - t["v6"]) * delta > 0 for t in teams.values())
    n = sum(totals.values())
    report = dict(scores=n, enrolled=len(rows), old=len(rows)-len(new), added=len(new), teams=teams,
                  original=sha(prior / "games.json"), additional=sha(out / "additional-games.json"),
                  firstSample=sha(ROOT / p["firstSample"]), selected=sha(out / "selected.json"),
                  manifests=sha(ROOT / p["public"] / "manifest.json"), protocol=sha(PROTOCOL),
                  binary=build["binary"], implementation=sha(Path(__file__)), difference=delta, agreeingTeams=agree,
                  gate=n>=20 and len(teams)>=3 and abs(delta)>=5 and agree>=3)
    save(out / "report.json", report)
    print(json.dumps(report))


if __name__ == "__main__":
    p = read(PROTOCOL)
    original = read(ROOT / p["original"])
    initial = read(ROOT / p["firstSample"])
    if sys.argv[1] == "collect":
        manifest = collect(p, original, initial)
        out = ROOT / "results" / p["id"]
        out.mkdir(exist_ok=False)
        added = extension(p, original, initial, manifest)
        save(out / "selected.json", added)
        print(len(manifest["games"]), "eligible archived games,", len(added), "additional private positions")
    elif sys.argv[1] == "score":
        out = ROOT / "results" / p["id"]
        if (out / "report.json").exists() or list(out.glob("*.prediction.json")):
            raise RuntimeError("Existing prediction artifacts require review")
        with compute_slot("Additional first-castle predictions"):
            evaluate(p, original, read(out / "selected.json"), out)
