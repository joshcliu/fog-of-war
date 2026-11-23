"""Inspect Greek Gift v34 losses and comparable wins under the Greek Gift top-30 scouting restriction."""
from datetime import datetime, timezone
import json
from pathlib import Path

from benchmarks.arena_scout import PublicClient

def run():
    out = Path("results/arena-greek-v34-mobility-2026-11-22")
    out.mkdir(exist_ok=True)
    client = PublicClient()
    def cache(name, path, **query):
        file = out / (name + ".json")
        if not file.exists():
            value = client.get(path, **query)
            tmp = file.with_suffix(".tmp")
            tmp.write_text(json.dumps(value, separators=(",", ":")))
            tmp.rename(file)
        return json.loads(file.read_text())
    board = cache("leaderboard", "/api/leaderboard")
    ranked = sorted((p for p in board["players"] if p["rating"] is not None and p["activeVersion"] is not None),key=lambda p:-p["rating"])
    allowed = {p["id"] for p in ranked[:30]}
    q = dict(white="Greek Gift v34", colors="any", limit=100, sort="played", order="desc")
    games = []
    while True:
        page = cache("page-"+str(len(games)), "/api/games", **q)
        games.extend(page["games"])
        if not page["nextCursor"]:
            break
        q["cursor"] = page["nextCursor"]
    assert len(set(g["id"] for g in games)) == len(games)
    losses, wins, draws = [], [], []
    for g in games:
        white = g["white"] == "Greek Gift" and g["whiteVersion"] == 34
        assert white or (g["black"] == "Greek Gift" and g["blackVersion"] == 34)
        g["seat"] = 0 if white else 1
        if g["result"] == ("1-0" if white else "0-1"): wins.append(g)
        elif g["result"] == ("0-1" if white else "1-0"): losses.append(g)
        else: draws.append(g)
    def eligible(g): return {g["whitePlayerId"],g["blackPlayerId"]} <= allowed
    audit = []
    selected = {g["id"]:g for g in losses if eligible(g)}
    for loss in list(selected.values()):
        comparable = [g for g in wins if g["seat"] == loss["seat"] and eligible(g)]
        for g in sorted(comparable,key=lambda g:(abs(loss["plies"]-g["plies"]),g["id"]))[:2]:
            selected[g["id"]] = g
    for gid,g in selected.items():
        replay=cache(gid,"/api/games/"+gid)
        assert replay["id"] == gid and replay["result"] == g["result"]
        moves = [f["move"] for f in replay["frames"][1+g["seat"]::2]]
        audit.append(dict(id=gid,side=g["seat"],result=g["result"],reason=g["reason"],plies=g["plies"],
                          lastMoves=moves[-16:],lastClocks=replay["frames"][-1]["clocks"],
                          reversals=sum(a[:2]==b[2:4] and a[2:4]==b[:2] for a,b in zip(moves,moves[1:]))))
    result=dict(checked=datetime.now(timezone.utc).isoformat(),games=len(games),wins=len(wins),draws=len(draws),losses=[g["id"] for g in losses],audit=audit)
    (out/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result)
if __name__=="__main__": run()
