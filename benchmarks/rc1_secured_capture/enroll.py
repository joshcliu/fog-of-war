"""Complete missing color/team cells using eligible current-version archived games."""
from pathlib import Path
import fcntl
import json
import re
import sys
import time
from urllib.request import urlopen,Request
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.public_policy.collect_v2 import Client,BASE,eligible,validate,now,read,sha,save

def main(root):
    root.mkdir(exist_ok=True)
    with (ROOT/"data/.public-replay-collection.lock").open("a+") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert not (root/"manifest.json").exists()
        snap=root/"leaderboard.json"
        if not snap.exists():
            with urlopen(Request(BASE+"/api/leaderboard",headers={"User-Agent":"Fogitos-public-research/1.0"}),timeout=25) as r:snap.write_bytes(r.read())
            time.sleep(1.05)
        ranks=read(snap)["players"];teams={t["id"]:t for t in ranks[:20]}
        client=Client(root);archive={};quota=16
        (root/"replays").mkdir(exist_ok=True)
        for name in ("Greek Gift","Farsight"):
            focal=next(x for x in ranks[:5] if x["name"]==name)
            for side in ("white","black"):
                count=0;cursor=None
                for i in range(3):
                    page=root/f'{focal["id"]}-{side}-{i}.json'
                    if not page.exists():
                        query={side:name+" v"+str(focal["activeVersion"]),"colors":"fixed","sort":"played","order":"desc","limit":100}
                        if cursor:query["cursor"]=cursor
                        page.write_bytes(client.get("/api/games",**query))
                    meta=read(page);assert meta["sort"]=="played" and meta["order"]=="desc"
                    for g in meta["games"]:
                        if count==quota:break
                        if not eligible(g,teams) or g[side+"PlayerId"]!=focal["id"] or g["id"] in archive:continue
                        assert re.fullmatch(r'[A-Za-z0-9_-]{1,64}',g["id"])
                        file=root/"replays"/(g["id"]+".json")
                        if not file.exists():
                            cached=next((f for f in (ROOT/"data").glob("public-top20-*/replays/"+file.name) if f!=file),None)
                            raw=cached.read_bytes() if cached else client.get("/api/games/"+g["id"])
                            validate(json.loads(raw),g,teams)
                            file.write_bytes(raw)
                        raw=file.read_bytes();validate(json.loads(raw),g,teams)
                        archive[g["id"]]=dict(id=g["id"],sha256=sha(raw),path=str(file.relative_to(ROOT)),**{s+"PlayerId":g[s+"PlayerId"] for s in ("white","black")})
                        count+=1
                    cursor=meta["nextCursor"]
                    if count==quota or not cursor:break
        save(root/"manifest.json",dict(checked=now(),bothTop20=True,activeVersionsOnly=True,ranking=sha(snap.read_bytes()),games=list(archive.values())))
        print("Verified eligible games",len(archive))
if __name__=="__main__":main(Path(sys.argv[1]).resolve())
