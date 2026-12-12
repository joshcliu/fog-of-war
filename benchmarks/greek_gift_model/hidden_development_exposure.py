"""How often would a private reply after a natural d4 actually be reached?"""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import OUT,read,save,compute_slot
from benchmarks.greek_gift_model.hidden_development import trigger


def observe(game,counts):
    counts["games"]+=1
    f=game["frames"]
    if len(f)<2 or f[1]["move"]!="d2d4":
        return
    counts["d4"]+=1
    if len(f)<4:
        counts["missingSecond"]+=1
        return
    if trigger("w",2,f[1]["move"],[f[1]["white"],f[2]["white"]]):
        counts["eligible"]+=1
        counts["choseKnight"]+=f[3]["move"]=="b1c3"
        counts["choseC4"]+=f[3]["move"]=="c2c4"


def main():
    linux=ROOT/"results/sketch5-v6-tactical-sampler-200-2026-11-21-v1/match"
    focal=Counter()
    for f in linux.glob("*/spec.json"):
        if read(f)["color"]=="white":
            with gzip.open(f.parent/"replay.json.gz","rt") as src:
                observe(json.load(src),focal)
    assert focal["games"]==100
    archive=ROOT/"data/public-top20-2026-11-13-v3"
    meta={r["id"]:r for r in read(archive/"selection.json")["games"]}
    public=Counter()
    by_black=defaultdict(Counter)
    for r in read(archive/"manifest.json")["games"]:
        m=meta[r["id"]]
        if "Greek Gift" in (m["white"],m["black"]):
            continue
        raw=(ROOT/r["path"]).read_bytes()
        assert sha256(raw).hexdigest()==r["sha256"]
        game=json.loads(raw)
        if game["timeControl"]!={"baseSeconds":180,"incrementSeconds":2}:
            continue
        observe(game,public)
        observe(game,by_black[game["black"]])
    result=dict(v7WhiteAgainstV6=focal,public=public,publicByBlackTeam=by_black,
                publicSample="All available standard-clock games in the Nov 13 top-20 snapshot excluding either Greek Gift seat. This archive predates deployed v7. Different White players choose their own openings.")
    save(OUT/"d4-knight-exposure.json",result)
    print(focal,public,len(by_black))


if __name__=="__main__":
    with compute_slot("Measure actual opportunity to use the knight after natural d4"):
        main()
