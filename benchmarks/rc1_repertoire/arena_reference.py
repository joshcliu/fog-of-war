"""Count official outcomes of the submitted checkpoint by opponent rank and color."""
from collections import Counter,defaultdict
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import sys
from urllib.request import Request,urlopen

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.public_policy.collect_v2 import BASE,Client,now,read,save,sha
from time import sleep


def main(out):
    out.mkdir(exist_ok=True)
    with (ROOT/"data/.public-replay-collection.lock").open("a+") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (out/"report.json").exists():
            raise FileExistsError(out/"report.json")
        standings=out/"standings.json"
        if not standings.exists():
            request=Request(BASE+"/api/leaderboard",headers={"User-Agent":"Fogitos-public-research/1.0"})
            with urlopen(request,timeout=30) as response: standings.write_bytes(response.read())
            sleep(1.05)
        teams=read(standings)["players"]
        rank={t["id"]:r for r,t in enumerate(teams,1)}
        active={t["id"]:t["activeVersion"] for t in teams}
        focal=next(t for t in teams if t["name"]=="Fogitos")
        assert focal["activeVersion"]==5
        rows={};pages={};client=Client(out); before=now()
        for side in ("white","black"):
            cursor=None;complete=False; ids=set()
            for i in range(12):
                query={side:"Fogitos v5","colors":"fixed","sort":"played","order":"desc","limit":100}
                if cursor: query["cursor"]=cursor
                target=out/f"{side}-{i}.json"
                if not target.exists():
                    raw=client.get("/api/games",**query)
                    with target.open("xb") as stream:stream.write(raw)
                page=read(target)
                assert page["sort"]=="played" and page["order"]=="desc"
                for g in page["games"]:
                    assert g[side+"PlayerId"]==focal["id"] and g[side+"Version"]==5
                    assert g["id"] not in ids
                    ids.add(g["id"])
                    if g["createdAt"]>before:continue
                    assert g["id"] not in rows
                    op="white" if side=="black" else "black"
                    oid=g[op+"PlayerId"]
                    score=.5 if g["result"]=="1/2-1/2" else float((g["result"]=="1-0")== (side=="white"))
                    rows[g["id"]]=dict(side=side,id=g["id"],opponent=g[op],rank=rank.get(oid),version=g[op+"Version"],
                            opponentActive=(active.get(oid)==g[op+"Version"]),points=score,reason=g["reason"],plies=g["plies"],date=g["createdAt"])
                if not page["nextCursor"]:
                    complete=True;break
                assert page["nextCursor"]!=cursor
                cursor=page["nextCursor"]
            pages[side]=dict(pages=i+1,complete=complete)
        panels=defaultdict(lambda:defaultdict(Counter))
        for r in rows.values():
            rk=r["rank"]
            band="unknown" if rk is None else "top5" if rk<=5 else "6to20" if rk<=20 else "21plus"
            for group in [band,"all", *(["active/"+band] if r["opponentActive"] else [])]:
                for side in (r["side"],"both"):
                    stats=panels[group][side]
                    stats["games"]+=1; stats["points"]+=r["points"]
                    stats["wins" if r["points"]==1 else "losses" if r["points"]==0 else "draws"]+=1
                    if r["points"]==0:stats[r["reason"]]+=1
        save(out/"report.json",dict(official=BASE+"/api/leaderboard",checked=before,rank=rank[focal["id"]],team={k:v for k,v in focal.items() if k!="ratingHistory" and len(str(v))<200},fifth={k:v for k,v in teams[4].items() if k in ("name","rating","elo","activeVersion")},pages=pages,panels=panels,results=list(rows.values()),collector=sha(Path(__file__).read_bytes())))
        print(json.dumps(dict(pages=pages,totals=panels["all"],top5=panels["top5"])))

if __name__=="__main__":main(Path(sys.argv[1]))
