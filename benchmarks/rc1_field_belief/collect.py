"""Freeze every eligible submitted-v5 game from the saved public ranking."""
import fcntl
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.public_policy.collect_v2 import Client, eligible, read, save, sha, validate

FIELD = ROOT / "results/arena-submitted-v5-field-2026-11-19-v2"
OUT = ROOT / "data/public-top20-submitted-v5-2026-11-19-v1"


def collect():
    OUT.mkdir(exist_ok=True)
    standings = read(FIELD / "standings.json")["players"]
    teams = {t["id"]: t for t in standings[:20]}
    focal = next(t for t in teams.values() if t["name"] == "Fogitos")
    assert focal["activeVersion"] == 5
    report = read(FIELD / "report.json")
    results = {g["id"]: g for g in report["results"]}
    public = {}
    for side in ("black", "white"):
        assert report["pages"][side]["complete"]
        for i in range(report["pages"][side]["pages"]):
            for game in read(FIELD / f"{side}-{i}.json")["games"]:
                if game["id"] in results and eligible(game, teams):
                    assert game[side+"PlayerId"] == focal["id"] and game["id"] not in public
                    public[game["id"]] = game
    assert len(public) == sum(g["opponentActive"] and 1 <= g["rank"] <= 20 for g in results.values())
    client = Client(OUT)
    games = []
    with (ROOT/"data/.public-replay-collection.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert not (OUT/"manifest.json").exists()
        (OUT/"replays").mkdir(exist_ok=True)
        for ident, game in sorted(public.items()):
            file = OUT/"replays"/(ident+".json")
            cached = next((f for f in (ROOT/"data").glob(f"public-top20-*/replays/{ident}.json") if f != file), None)
            raw = file.read_bytes() if file.exists() else cached.read_bytes() if cached else client.get("/api/games/"+ident)
            replay = json.loads(raw)
            validate(replay, game, teams)
            assert (replay["result"], replay["reason"],len(replay["frames"])-1) == (game["result"],game["reason"],game["plies"])
            if not file.exists():
                with file.open("xb") as stream: stream.write(raw)
            games.append(dict(**results[ident],sha256=sha(raw),path=str(file.relative_to(ROOT))))
        save(OUT/"manifest.json",dict(games=games,bothTop20=True,activeVersionsOnly=True,checked=report["checked"],
             standings=str((FIELD/"standings.json").relative_to(ROOT)),standingsSha256=sha((FIELD/"standings.json").read_bytes())))
    print("Archived eligible games",len(games))


if __name__ == "__main__":
    collect()
