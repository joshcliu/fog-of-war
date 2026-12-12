"""Compare complete common move prefixes and the time policies actually applied there."""
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import gzip
import json
from pathlib import Path
import sys

from benchmarks.greek_gift_model.qualify_opening import ROOT, read, save


def inspect(study, local):
    folder = ROOT / "results" / study
    closed = (folder / ("closed.jsonl" if local else "match-closed.jsonl")).read_bytes()
    roster = read(folder / ("roster.json" if local else "match-roster.json"))
    if local:
        specs = {(s, c, o, a) for s, c, o, a in roster}
        arms = ["off", "late", "split"]
    else:
        specs = {(r["seed"], r["color"], r["opponent"], r["arm"]) for r in roster}
        arms = ["ordinary", "scheduled", "pressure"]
    groups = defaultdict(dict)
    reviewed, errors = [], []
    for line in closed.splitlines():
        item = json.loads(line)
        if not local and not item["ok"]:
            errors.append(item)
            continue
        row = item if local else item["row"]
        seed, color, opponent, arm = (row[k] for k in ("seed","color","opponent","arm"))
        assert (seed,color,opponent,arm) in specs and arm not in groups[seed,color,opponent]
        groups[seed,color,opponent][arm] = row["id"]
        reviewed.append(row)
    by_id = {r["id"]:r for r in reviewed}

    @lru_cache(maxsize=12)
    def load(gid):
        r = by_id[gid]
        dest = folder / ("games" if local else "match") / gid
        audit = read(dest / ("audit.json" if local else "audited.json"))
        assert all(audit[k] == v for k,v in r.items())
        with gzip.open(dest/"replay.json.gz","rt") as f:
            game = json.load(f)
        seat = int(r["color"] == "black")
        assert game["id"] == gid and game["timeControl"] == {"baseSeconds":180,"incrementSeconds":2}
        assert game["result"] in ("1-0","0-1","1/2-1/2") and game.get("failedSide")==r["forfeit"]
        point = .5 if game["result"]=="1/2-1/2" else float((game["result"]=="0-1")==bool(seat))
        assert point == r["points"]
        if local:
            stream = (dest/"focal.jsonl").read_text().splitlines()
        else:
            with gzip.open(dest/(r["color"]+".jsonl.gz"),"rt") as f:
                stream = f.readlines()
        trace = [json.loads(line) for line in stream]
        for j,t in enumerate(trace):
            ply = 2*j+seat
            if ply+1>=len(game["frames"]):
                assert game.get("failedSide") and j==len(trace)-1
                continue
            assert t["decision"]==j+1 and t["move"]==game["frames"][ply+1]["move"]
            assert abs(t["bank"]-game["frames"][ply]["clocks"][seat])<.0001
        return game["frames"], trace

    def compare(gids, a, b):
        fa,ta = load(gids[a])
        fb,tb = load(gids[b])
        r,s = by_id[gids[a]],by_id[gids[b]]
        seat = int(r["color"]=="black")
        first_offer = first_work = first_unknown = None
        difference = None
        for ply,(next_a,next_b) in enumerate(zip(fa[1:],fb[1:])):
            prior_a,prior_b = fa[ply],fb[ply]
            assert all(prior_a[k]==prior_b[k] for k in ("ply","board","white","black","move"))
            focal = ply%2==seat
            if focal:
                turn = ply//2
                if turn >= min(len(ta),len(tb)):
                    if first_unknown is None:
                        first_unknown=ply
                else:
                    x,y = ta[turn],tb[turn]
                    if local:
                        # Preparation happens after choosing. The earliest it can
                        # affect our move is the next time our side acts.
                        if abs(x.get("followingUse",0)-y.get("followingUse",0))>.001 or x.get("preparedUsed",0)!=y.get("preparedUsed",0):
                            if first_work is None:
                                first_work=ply
                    else:
                        if x.get("creditGranted",False)!=y.get("creditGranted",False) and first_work is None:
                            first_work=ply
                    offer_now = ((abs(x.get("openingSpend",0)-y.get("openingSpend",0))>.001
                                  or abs(x.get("openingDeposit",0)-y.get("openingDeposit",0))>.001) if local
                                 else x.get("creditGranted",False)!=y.get("creditGranted",False))
                    if offer_now and first_offer is None:
                        first_offer=ply
            if next_a["move"]!=next_b["move"]:
                difference = dict(ply=ply,focal=focal,ownTurn=ply//2+1 if focal else None,
                                  moves=[next_a["move"],next_b["move"]])
                break
        if difference is None:
            category = "identical played prefix"
        elif first_work is not None:
            category = "unequal work by first difference"
        elif first_unknown is not None:
            category = "missing trace before difference"
        elif local and first_offer is not None and first_offer < difference["ply"]:
            category = "prior allocation, no measured next-search use"
        else:
            category = "before unequal work"
        return dict(ids=[gids[a],gids[b]], arms=[a,b], opponent=r["opponent"],color=r["color"],seed=r["seed"],
                    points=[r["points"],s["points"]], category=category,firstDifferentWork=first_work,
                    firstUnequalAllocation=first_offer,firstDifference=difference)

    pairs = []
    for key,gids in sorted(groups.items()):
        for a,b in combinations(arms,2):
            if a in gids and b in gids:
                pairs.append(compare(gids,a,b))
    summary = {}
    for a,b in combinations(arms,2):
        panel = [p for p in pairs if p["arms"]==[a,b]]
        summary[a+"/"+b] = dict(pairs=len(panel),byFirstDifference=dict(Counter(p["category"] for p in panel)),
                                 points=[sum(p["points"][i] for p in panel) for i in range(2)])
    digest = sha256(closed).hexdigest()
    result=dict(verifiedGames=len(reviewed),errors=errors,forfeits=[r["id"] for r in reviewed if r["forfeit"]],
                totals=summary,closedHash=digest,script=sha256(Path(__file__).read_bytes()).hexdigest(),cases=pairs)
    path = folder / f"opening-divergence-{len(reviewed)}-{digest[:8]}.json"
    save(path,result)
    print(path.name, json.dumps(summary))


if __name__=="__main__":
    name = sys.argv[1]
    inspect(name, name.startswith("local-"))
