"""Match early turn clocks on prior private history and bank, holding out v30."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from benchmarks.greek_gift_model.collect_month import OUT as ARCHIVE
from benchmarks.greek_gift_model.qualify_opening import OUT, ROOT, compute_slot, read, save

PROTOCOL = Path(__file__).with_name("predictable_reply_protocol.json")
TRAIN = (25, 27, 28, 29)


def decisions(game, side):
    frames = game["frames"]
    seat = int(side == "black")
    history = sha256(side.encode())
    for ply, frame in enumerate(frames[:20]):
        assert frame["ply"] == ply and len(frame[side]) == 64
        our_turn = ply % 2 == seat
        turn = ply // 2 + 1
        if our_turn and turn >= 3 and ply + 1 < len(frames):
            bank = frame["clocks"][seat]
            after = frames[ply + 1]["clocks"]
            assert frame["clocks"][1-seat] == after[1-seat]
            charged = bank + 2 - after[seat]
            assert charged >= -0.00001
            yield history.hexdigest(), frame[side], dict(
                game=game["id"], side=side, turn=turn, bank=bank, seconds=max(0., charged))
        history.update(frame[side].encode("ascii"))
        if our_turn and ply + 1 < len(frames):
            history.update(b"/" + frames[ply + 1]["move"].encode("ascii") + b"/")


def pair(rows):
    common, rare = rows["common"], rows["rare"]
    distances = sorted((abs(a["bank"]-b["bank"]), a["game"], b["game"], i, j)
                       for i,a in enumerate(common) for j,b in enumerate(rare)
                       if abs(a["bank"]-b["bank"]) <= 2)
    used = set()
    for distance, ga, gb, i, j in distances:
        if ga in used or gb in used:
            continue
        used.update((ga, gb))
        a, b = common[i], rare[j]
        yield dict(common=a, rare=b, bankDifference=distance, saving=b["seconds"]-a["seconds"])


def describe(pairs):
    if not pairs:
        return {"pairs": 0, "parents": 0}
    parents = defaultdict(list)
    for p in pairs:
        parents[p["parent"]].append(p["saving"])
    return dict(pairs=len(pairs), parents=len(parents),
                distinctGames=len({p[k]["game"] for p in pairs for k in ("common","rare")}),
                medianSaving=median(p["saving"] for p in pairs),
                medianOfParentMedians=median(median(v) for v in parents.values()),
                commonMedian=median(p["common"]["seconds"] for p in pairs),
                rareMedian=median(p["rare"]["seconds"] for p in pairs),
                subsecond={k:sum(p[k]["seconds"]<1 for p in pairs) for k in ("common","rare")})


def main():
    selection = {r["id"]:r for r in read(ARCHIVE/"selection.json")}
    counts, groups = defaultdict(Counter), defaultdict(list)
    games = Counter()
    for ref in read(ARCHIVE/"manifest.json")["games"]:
        meta = selection[ref["id"]]
        side = "white" if meta["white"] == "Greek Gift" else "black"
        version = meta[side+"Version"]
        if version not in (*TRAIN, 30):
            continue
        raw = (ROOT/ref["path"]).read_bytes()
        assert sha256(raw).hexdigest() == ref["sha256"]
        g = json.loads(raw)
        assert g["id"] == ref["id"] and g[side] == "Greek Gift" and g[side+"Version"] == version
        assert g["timeControl"] == {"baseSeconds":180,"incrementSeconds":2}
        games[version] += 1
        for key, view, row in decisions(g, side):
            if version in TRAIN:
                counts[key][view] += 1
            else:
                groups[key].append((view,row))
    totals = Counter()
    pairs = []
    for key, rows in sorted(groups.items()):
        counts_here = counts[key]
        n = counts_here.total()
        ranked = counts_here.most_common()
        if n < 10 or ranked[0][1] < .50*n or (len(ranked)>1 and ranked[0][1]==ranked[1][1]):
            totals["noQualifiedTrainingParent"] += len(rows)
            continue
        buckets = {"common":[], "rare":[]}
        for view, row in rows:
            if view == ranked[0][0]:
                bucket = "common"
            elif counts_here[view] <= .20*n:
                bucket = "rare"
            else:
                totals["intermediateFrequency"] += 1
                continue
            totals[bucket] += 1
            buckets[bucket].append(dict(row, previousCount=counts_here[view], previousTotal=n))
        pairs.extend(dict(p,parent=key) for p in pair(buckets))
    overall = describe(pairs)
    bands = {f"{a}-{b}":describe([p for p in pairs if a<=p["common"]["turn"]<=b]) for a,b in ((3,5),(6,10))}
    by_turn = {str(i):describe([p for p in pairs if p["common"]["turn"]==i]) for i in range(3,11)}
    by_color = {s:describe([p for p in pairs if p["common"]["side"]==s]) for s in ("white","black")}
    assert totals.total() == sum(map(len,groups.values()))
    for turn in range(3,11):
        ids = [p[k]["game"] for p in pairs for k in ("common","rare") if p[k]["turn"]==turn]
        assert len(ids)==len(set(ids))
    qualifies = bool(pairs) and overall["medianSaving"]>=.5 and all(
        b["parents"]>=5 and b["medianSaving"]>=.5 for b in bands.values())
    result = dict(protocolHash=sha256(PROTOCOL.read_bytes()).hexdigest(), sourceHash=sha256(Path(__file__).read_bytes()).hexdigest(),
                  manifestHash=sha256((ARCHIVE/"manifest.json").read_bytes()).hexdigest(), games=games, decisionCounts=totals,
                  overall=overall, bands=bands, byTurn=by_turn, byColor=by_color, investigate=qualifies, matched=pairs)
    save(OUT/"predictable-reply-clocks.json",result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("matched","byTurn")}, indent=2))


if __name__ == "__main__":
    with compute_slot("Compare opening reply times on matched private histories"):
        main()
