"""Freeze the Fogitos v7 game index, then fetch only both-top-20 public replays."""
import json
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from benchmarks.arena_scout import PublicClient

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/arena-v7-material-2026-11-22"
TEAM = "be376c75a2334ec0b6e93a46d7e2a78a"

def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, separators=(",",":"))+"\n")
    temp.replace(path)

def read(path):
    return json.loads(path.read_bytes())

def collect():
    (OUT/"replays").mkdir(parents=True,exist_ok=True)
    client = PublicClient()
    pagepath = OUT/"first-page.json"
    boardpath = OUT/"leaderboard.json"
    q=dict(white="Fogitos v7",colors="any",limit=100,sort="played",order="desc")
    if not boardpath.exists(): save(boardpath,client.get("/api/leaderboard"))
    if not pagepath.exists(): save(pagepath,client.get("/api/games",**q))
    ranks=sorted((t for t in read(boardpath)["players"] if t["rating"] is not None and t["activeVersion"] is not None),key=lambda t:-t["rating"])
    top={t["id"] for t in ranks[:20]}
    roster=OUT/"roster.json"
    if not roster.exists():
        page=read(pagepath)
        games=list(page["games"])
        total=page["summary"]["total"]
        while page["nextCursor"]:
            page=client.get("/api/games",cursor=page["nextCursor"],**q)
            games.extend(page["games"])
        assert len({g["id"] for g in games})==len(games)==total
        for g in games:
            assert any(g[s+"PlayerId"]==TEAM and g[s+"Version"]==7 for s in ("white","black"))
        save(roster,dict(asOf=datetime.now(timezone.utc).isoformat(),all=games,eligible=[g["id"] for g in games if {g["whitePlayerId"],g["blackPlayerId"]}<=top]))
    selection=read(roster)
    staged={}
    ids=set(selection["eligible"])
    for f in (ROOT/"data").glob("public-*/manifest.json"):
        manifest=read(f)
        for row in manifest.get("games",[]):
            if isinstance(row,dict) and row.get("id") in ids and "path" in row:
                path=ROOT/row["path"]
                if path.is_file() and sha256(path.read_bytes()).hexdigest()==row.get("sha256"):
                    staged[row["id"]]=path
    duck=ROOT/"results/local-v7-duck-fcjs0bw8-review/replay.json"
    if duck.is_file(): staged["fcjs0bw8"]=duck
    print("selected",len(ids),"of",len(selection["all"]),"previously cached",len(ids & staged.keys()),flush=True)
    receipts=[]
    for g in selection["all"]:
        gid=g["id"]
        if gid not in ids:continue
        assert {g["whitePlayerId"],g["blackPlayerId"]}<=top
        dest=OUT/"replays"/(gid+".json")
        if not dest.exists():
            value=read(staged[gid]) if gid in staged else client.get("/api/games/"+gid)
            assert all(value[k]==g[k] for k in ("id","whitePlayerId","blackPlayerId","whiteVersion","blackVersion","result","reason"))
            assert value["frames"][-1]["ply"]==g["plies"]
            save(dest,value)
        receipts.append(dict(id=gid,sha256=sha256(dest.read_bytes()).hexdigest()))
        if len(receipts)%25==0:print("verified",len(receipts),flush=True)
    save(OUT/"manifest.json",dict(files=receipts,eligible=len(ids),entrants=[t["name"] for t in ranks[:20]]))
    print("complete",len(receipts),flush=True)

if __name__=="__main__": collect()

