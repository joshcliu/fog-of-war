"""Refresh actual Fogitos–Greek Gift outcomes after the month collector releases the API."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
import fcntl
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.public_policy.collect_v2 import Client
from benchmarks.greek_gift_model.qualify_opening import read,save


def main():
    dest=ROOT/"results/arena-greek-gift-head-to-head-2026-11-22"
    dest.mkdir(exist_ok=True)
    with (ROOT/"data/.public-replay-collection.lock").open("a+") as guard:
        print("Waiting for the public API slot",flush=True)
        fcntl.flock(guard,fcntl.LOCK_EX)
        if (dest/"summary.json").exists():
            return
        time.sleep(1.1)
        client=Client(dest)
        total=defaultdict(Counter);games={}
        for side,other in (("white","black"),("black","white")):
            query={side:"Fogitos",other:"Greek Gift","colors":"fixed","sort":"played","order":"desc","limit":100}
            seen_cursors=set()
            for i in range(100):
                page=json.loads(client.get("/api/games",**query))
                save(dest/(side+f"-{i}.json"),page)
                for g in page["games"]:
                    assert g[side]=="Fogitos" and g[other]=="Greek Gift" and g["id"] not in games
                    if g["result"] not in ("1-0","0-1","1/2-1/2"):
                        continue
                    result="D" if g["result"]=="1/2-1/2" else "W" if g["result"]==("1-0" if side=="white" else "0-1") else "L"
                    key=(g[side+"Version"],g[other+"Version"],side)
                    total[key][result]+=1;games[g["id"]]=key
                cursor=page.get("nextCursor")
                if not cursor:
                    break
                assert cursor not in seen_cursors
                seen_cursors.add(cursor);query["cursor"]=cursor
            else:
                raise RuntimeError("Public matchup paging did not end")
        old=ROOT/"results/arena-greek-gift-head-to-head-2026-11-21"
        old_ids={r["id"] for side in ("black","white") for r in read(old/(side+".json"))["response"]["games"]}
        assert old_ids<=games.keys()
        result=dict(asOf=datetime.now(timezone.utc).isoformat(),games=len(games),newGameIds=sorted(games.keys()-old_ids),
                    v7Games=sum(sum(c.values()) for (v,_,_),c in total.items() if v==7),
                    groups=[dict(fogitos=v,greek=o,color=s,wdl=c) for (v,o,s),c in sorted(total.items())])
        save(dest/"summary.json",result);print(result,flush=True)


if __name__=="__main__":
    main()
