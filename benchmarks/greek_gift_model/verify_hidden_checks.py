"""Version-disjoint check of the escape rates after visible and invisible threats."""
from collections import Counter
import fcntl
from hashlib import sha256
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.hidden_checks import audit
from benchmarks.greek_gift_model.qualify_opening import DATA, HERE, OUT, PLAN, compute_slot, inventory, read, save


def roster():
    _, earlier = inventory()
    excluded = {r["id"] for r in read(ROOT/PLAN["historicalPilot"]["archive"])}
    excluded.update(earlier["white"] + earlier["black"])
    selected = read(DATA/"selection.json")
    rows = []
    for side in ("white", "black"):
        eligible = [g for g in selected if g[side] == "Greek Gift" and g[side+"Version"] == 30 and g["id"] not in excluded]
        rows.extend(sorted(eligible, key=lambda g: sha256(g["id"].encode()).digest())[:40])
    assert len(rows) == len({g["id"] for g in rows}) == 80
    return rows


def summarize(rows, defender):
    # For each game the tuple holds (misses, opportunities) for identical and changed views.
    by_color = {"white": [], "black": []}
    teams = Counter()
    for row in rows:
        counts = [0, 0, 0, 0]
        for event in row["events"]:
            if (event["defender"] == "Greek Gift") != (defender == "Greek Gift") or not event["surviving"]:
                continue
            group = 0 if event["viewUnchanged"] else 2
            counts[group+1] += 1
            if event["lost"]:
                counts[group] += 1
                if event["viewUnchanged"]:
                    teams[row["opponent"]] += 1
        by_color[row["side"]].append(counts)
    def rates(items):
        hidden_misses, hidden_n, other_misses, other_n = map(sum, zip(*items))
        difference = hidden_misses/hidden_n - other_misses/other_n if hidden_n and other_n else None
        return dict(hiddenMisses=hidden_misses, hiddenOpportunities=hidden_n,
                    changedMisses=other_misses, changedOpportunities=other_n, difference=difference)
    totals = rates(by_color["white"] + by_color["black"])
    rng = random.Random(84755)
    diffs = []
    for _ in range(4000):
        draw = rng.choices(by_color["white"], k=40) + rng.choices(by_color["black"], k=40)
        difference = rates(draw)["difference"]
        if difference is not None:
            diffs.append(difference)
    diffs.sort()
    interval = ([diffs[int(.025*len(diffs))], diffs[min(int(.975*len(diffs)),len(diffs)-1)]] if diffs else None)
    return dict(**totals, interval=interval, validBootstrapDraws=len(diffs), missedByOpponent=teams,
                noEscapableThreat=sum(not (a[1]+a[3]) for group in by_color.values() for a in group))


def main():
    enrolled = roster()
    paths = {g["id"]: DATA/"replays"/(g["id"]+".json") for g in enrolled}
    if any(not path.exists() for path in paths.values()):
        with (ROOT/"data/.public-replay-collection.lock").open("r") as guard:
            print("Waiting for the verified archive",flush=True)
            while any(not path.exists() for path in paths.values()):
                try:
                    fcntl.flock(guard, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError:
                    time.sleep(10)
                    continue
                manifest = read(DATA/"manifest.json")
                paths = {r["id"]: ROOT/r["path"] for r in manifest["games"]}
                break
    rows = []
    with compute_slot("Check invisible king threats in 80 previously unused v30 games"):
        for g in enrolled:
            path = paths[g["id"]]
            game = read(path)
            assert all(g[k] == game[k] for k in ("id","white","black","whiteVersion","blackVersion","result","reason"))
            side = "white" if g["white"] == "Greek Gift" else "black"
            rows.append(dict(id=g["id"], side=side, opponent=g["black" if side == "white" else "white"],
                             sha256=sha256(path.read_bytes()).hexdigest(), reason=g["reason"], events=list(audit(game))))
        greek = summarize(rows, "Greek Gift")
        field = summarize(rows, "other teams")
        qualifies = bool(greek["hiddenMisses"] >= 5 and len(greek["missedByOpponent"]) >= 3
                         and greek["interval"] and greek["interval"][0] > 0)
        summary = dict(greekDefends=greek, fieldDefends=field, qualifies=qualifies,
                       terminalReasons=Counter(r["reason"] for r in rows),
                       protocolSha256=sha256((HERE/"hidden_checks_protocol.json").read_bytes()).hexdigest())
        save(OUT/"v30-hidden-checks.json", dict(**summary,games=rows))
        print(summary)


if __name__ == "__main__":
    main()
