"""Freeze one month of both-color public games against the current top 30."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
import fcntl
import hashlib
import json
import os
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.arena_scout import PublicClient
from benchmarks.public_policy.collect_v2 import Client, validate

OUT = ROOT / "data/public-top30-greek-gift-month-2026-11-21-v1"
SIDES = ("white", "black")


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2) + "\n")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_bytes())


def timestamp(v):
    return datetime.fromisoformat(v.replace("Z", "+00:00"))


def inventory():
    path = OUT / "snapshot.json"
    if path.exists():
        return read(path)
    client = PublicClient()
    listing = client.get("/api/leaderboard")
    end = datetime.now(timezone.utc)
    ranked = sorted((t for t in listing["players"] if t["rating"] is not None and t["activeVersion"] is not None),
                    key=lambda t: -t["rating"])[:30]
    target = next(t for t in ranked if t["name"] == "Greek Gift")
    assert len({t["id"] for t in ranked}) == 30
    frozen = dict(team=target["id"], end=end.isoformat(), start=(end-timedelta(days=30)).isoformat(),
                  ranked=ranked, rankBasis="rank at metadata collection; all historical bot versions eligible")
    save(OUT / "leaderboard.json", listing)
    save(path, frozen)
    time.sleep(1.06)
    return frozen


def selection(snapshot, client):
    manifest = OUT / "selection.json"
    if manifest.exists():
        return read(manifest)
    ranked = {t["id"] for t in snapshot["ranked"]}
    start, end = map(timestamp, (snapshot["start"], snapshot["end"]))
    chosen = {}
    for side, other in (SIDES, SIDES[::-1]):
        cursor = None
        cursors = set()
        page_number = 0
        latest = None
        while True:
            path = OUT / "pages" / f"{side}-{page_number:04d}.json"
            query = {side:"Greek Gift", "colors":"fixed", "sort":"played", "order":"desc", "limit":100}
            if cursor:
                query["cursor"] = cursor
            if path.exists():
                record = read(path)
                assert record["query"] == query
                page = record["response"]
            else:
                page = json.loads(client.get("/api/games", **query))
                save(path, dict(query=query,response=page))
            assert (page["sort"], page["order"]) == ("played","desc")
            for g in page["games"]:
                stamp = timestamp(g["createdAt"])
                # The API's stable cursor orders by game creation time.
                if latest is not None and stamp > latest:
                    raise ValueError("game ordering changed")
                latest = stamp
                assert g[side+"PlayerId"] == snapshot["team"]
                if start <= stamp <= end and g[other+"PlayerId"] in ranked and g[other+"PlayerId"] != snapshot["team"]:
                    assert re.fullmatch(r"[A-Za-z0-9_-]{1,64}",g["id"]) and g["result"] in ("1-0","0-1","1/2-1/2")
                    assert g["id"] not in chosen or chosen[g["id"]]==g
                    chosen[g["id"]] = g
            cursor = page.get("nextCursor")
            if not cursor or (latest is not None and latest < start):
                break
            assert cursor not in cursors and page["games"]
            cursors.add(cursor)
            page_number += 1
    records=sorted(chosen.values(),key=lambda g:g["id"])
    save(manifest,records)
    return records


def collect():
    (OUT / "pages").mkdir(exist_ok=True)
    (OUT / "replays").mkdir(exist_ok=True)
    if (OUT / "manifest.json").exists():
        return
    snap=inventory()
    client=Client(OUT)
    games=selection(snap,client)
    local=defaultdict(list)
    for pattern in ("data/*/replays/*.json","data/replays/*.json","results/arena*/replays/*.json"):
        for path in ROOT.glob(pattern):
            if OUT not in path.parents:
                local[path.stem].append(path)
    # Audit all cached games first. Hash order distributes initial new arrivals
    # over the whole month, independent of the game outcome or its length.
    ordered=sorted(games,key=lambda g:(g["id"] not in local,hashlib.sha256(g["id"].encode()).digest()))
    files=[]
    cached=0
    downloaded=0
    def progress():
        save(OUT/"progress.json",dict(pid=os.getpid(),asOf=datetime.now(timezone.utc).isoformat(),
             selected=len(games),verified=len(files),reused=cached,downloaded=downloaded))
    progress()
    for meta in ordered:
        gid=meta["id"]
        path=OUT/"replays"/(gid+".json")
        available=([path] if path.exists() else []) + sorted(local[gid])
        raw=None
        # The only version check here is equality to the version actually
        # played in this match, already enrolled from the frozen ranking.
        versions={meta[side+"PlayerId"]:{"activeVersion":meta[side+"Version"]} for side in SIDES}
        for prev in available:
            candidate=prev.read_bytes()
            replay=json.loads(candidate)
            if replay.get("id")==gid and "frames" in replay and all(k in replay for k in ("whitePlayerId","blackPlayerId")):
                validate(replay,meta,versions)
                raw=candidate;path=prev
                break
        if raw is None:
            raw=client.get("/api/games/"+gid)
            replay=json.loads(raw)
            validate(replay,meta,versions)
            tmp=path.with_suffix(".part")
            tmp.write_bytes(raw); tmp.replace(path)
            downloaded+=1
        else:
            cached+=1
        assert replay["result"]==meta["result"] and len(replay["frames"])-1==meta["plies"]
        files.append(dict(id=gid,path=str(path.relative_to(ROOT)),sha256=hashlib.sha256(raw).hexdigest()))
        if len(files)%10==0 or len(files)==len(games):
            progress()
    assert len(files)==len({x["id"] for x in files})==len(games)
    save(OUT/"manifest.json",dict(start=snap["start"],end=snap["end"],games=files,top30Ids=[t["id"] for t in snap["ranked"]]))
    print(f"Verified {len(files)} public replays ({cached} cached, {downloaded} retrieved).",flush=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    with (ROOT/"data/.public-replay-collection.lock").open("a+") as guard:
        fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        collect()
