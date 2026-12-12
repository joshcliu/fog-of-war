"""Collect an outcome-blind, current-version sample of the leader's Black games."""
from pathlib import Path
import fcntl
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.public_policy.collect_v2 import BASE, Client, eligible, now, read, save, sha, validate


def main(protocol):
    plan = read(protocol)
    out = ROOT/plan["dataset"]
    with (ROOT/"data/.public-replay-collection.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (out/"manifest.json").exists():
            raise FileExistsError(out/"manifest.json")
        snapshot = read(out/"leaderboard.json")
        teams = {p["id"]:p for p in snapshot["players"][:20]}
        leader = snapshot["players"][0]
        assert len(teams)==20 and leader["name"]=="Greek Gift" and leader["activeVersion"]==30
        client = Client(out)
        cursor = None
        selected = {}
        for i in range(6):
            query = dict(black=f"{leader['name']} v{leader['activeVersion']}", colors="fixed",sort="played",order="desc",limit=100)
            if cursor:
                query["cursor"]=cursor
            pagepath = out/f"page-{i}.json"
            if not pagepath.exists():
                raw = client.get("/api/games",**query)
                with pagepath.open("xb") as f: f.write(raw)
            page = read(pagepath)
            assert page["sort"]=="played" and page["order"]=="desc"
            for g in page["games"]:
                if eligible(g,teams) and g["blackPlayerId"]==leader["id"] and len(selected)<80:
                    assert re.fullmatch(r"[A-Za-z0-9_-]{1,64}",g["id"])
                    selected[g["id"]] = g
            if not page["nextCursor"] or len(selected)==80:
                break
            assert cursor != page["nextCursor"]
            cursor=page["nextCursor"]
        replaydir=out/"replays"
        replaydir.mkdir(exist_ok=True)
        archive=[]
        for game in selected.values():
            target = replaydir/(game["id"]+".json")
            assert eligible(game,teams) and game["blackPlayerId"]==leader["id"]
            if not target.exists():
                cached = next((p for p in (ROOT/"data").glob("public-top20-*/replays/"+target.name) if p!=target),None)
                raw = cached.read_bytes() if cached else client.get("/api/games/"+game["id"])
                validate(json.loads(raw),game,teams)
                with target.open("xb") as f: f.write(raw)
            raw=target.read_bytes()
            validate(json.loads(raw),game,teams)
            archive.append(dict(id=game["id"],path=str(target.relative_to(ROOT)),sha256=sha(raw),
                                white=game["whitePlayerId"],black=game["blackPlayerId"],url=BASE+"/api/games/"+game["id"]))
        save(out/"manifest.json", dict(completedAt=now(),bothTop20=True,onlyActiveVersions=True,games=archive,
             leader=leader["id"],version=leader["activeVersion"],protocol=sha(protocol.read_bytes()),
             leaderboard=sha((out/"leaderboard.json").read_bytes()),collector=sha(Path(__file__).read_bytes())))
        print("Saved",len(archive),"verified public games.")


if __name__=="__main__":
    main(Path(sys.argv[1]))
