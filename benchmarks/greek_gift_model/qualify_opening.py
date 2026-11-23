"""Fit a private book and score it on version-disjoint, game-disjoint opening histories."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.move_baseline import PLAN, interval
from benchmarks.greek_gift_model.opening_book import OpeningBook
from benchmarks.public_policy.private_stream import export_actor

HERE = Path(__file__).resolve().parent
OUT = ROOT / "results/greek-gift-opening-book-2026-11-21-v1"
DATA = ROOT / PLAN["data"]


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    data = json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if path.exists():
        assert path.read_text() == data, f"Frozen artifact differs: {path}"
    else:
        with path.open("x") as f:
            f.write(data)


def turns(game, side):
    rows = export_actor(game, side, stop_ply=11)
    for row in rows:
        f = row["features"]
        ply = f["ply"]
        start = max(0, ply-1)
        yield [frame[side] for frame in game["frames"][start:ply+1]], f["legal"], row["target"]


def inventory():
    archive = read(ROOT / PLAN["historicalPilot"]["archive"])
    old = {r["id"] for r in archive}
    selected = read(DATA / "selection.json")
    dev = {}
    for side in ("black", "white"):
        games = [r for r in selected if r["id"] not in old and r[side] == "Greek Gift" and r[side+"Version"] == 30]
        dev[side] = sorted((r["id"] for r in games), key=lambda gid: sha256(gid.encode()).digest())[:24]
        assert len(set(dev[side])) == 24
    train = [r for r in archive if r["version"] in (27, 28)]
    assert len(train) == len({r["id"] for r in train}) == 190
    return train, dev


def train_book(train, field=False):
    frequency = defaultdict(Counter)
    opponents = defaultdict(set)
    general = defaultdict(Counter)
    for row in train:
        game = read(ROOT / row["file"])
        side = row["side"]
        other = "white" if side == "black" else "black"
        team = game[other+"PlayerId"]
        seat = other if field else side
        book = OpeningBook({},seat,0)
        for views, _, action in turns(game,seat):
            key = book.observe(views)
            frequency[key][action] += 1
            opponents[key].add(team)
            general[(seat, book.turn)][action] += 1
            book.commit(action)
    table = {k:{"moves":dict(v), "teams":len(opponents[k])} for k,v in frequency.items()
             if field or (sum(v.values()) >= 5 and len(opponents[k]) >= 2)}
    return table, general


def distribution(counts, legal):
    total = sum(counts.get(m,0) for m in legal)
    return {m:counts.get(m,0)/total if total else 1/len(legal) for m in legal}


def brier(probs, actual):
    return sum((p - int(m == actual))**2 for m,p in probs.items())


def grade(game, side, table, field, general):
    book = OpeningBook(table, side, 0)
    covered = []
    opportunities = 0
    for views, legal, actual in turns(game, side):
        entry = book.lookup(views)
        opportunities += int(book.turn > 1)
        if entry:
            assert set(entry["moves"]) <= set(legal)
            probs = distribution(entry["moves"], legal)
            reference = field.get(book.history.hexdigest(),{}).get("moves", general[(side,book.turn)])
            if book.turn > 1:
                covered.append(dict(turn=book.turn, actual=actual, mass=probs[actual],
                    brier=brier(probs,actual), field=brier(distribution(reference,legal),actual),
                    supportedGames=sum(entry["moves"].values())))
            if actual not in entry["moves"]:
                book.active = False
        book.commit(actual)
    other = "black" if side=="white" else "white"
    return dict(id=game["id"], opponent=game[other], opportunities=opportunities, covered=covered)


def main(fit_only):
    OUT.mkdir(exist_ok=True)
    train, dev = inventory()
    save(OUT/"roster.json",dict(train=sorted(r["id"] for r in train),development=dev,
         protocolSha256=sha256((HERE/"book_protocol.json").read_bytes()).hexdigest()))
    table,_ = train_book(train)
    save(OUT/"book.json",table)
    if fit_only:
        return
    field,general = train_book(train,field=True)
    values = {}
    for side,ids in dev.items():
        games = []
        for gid in ids:
            game = read(DATA/"replays"/(gid+".json"))
            assert game["id"] == gid and game[side] == "Greek Gift" and game[side+"Version"]==30
            games.append(grade(game,side,table,field,general))
        supported = [g for g in games if g["covered"]]
        n = sum(len(g["covered"]) for g in supported)
        possible = sum(g["opportunities"] for g in games)
        teams = len({g["opponent"] for g in supported})
        delta = [statistics.fmean(x["brier"]-x["field"] for x in g["covered"]) for g in supported]
        mean = statistics.fmean(delta) if delta else None
        values[side] = dict(covered=n,possible=possible, teams=teams, supportedGames=len(supported),
            actualInBook=sum(x["mass"]>0 for g in supported for x in g["covered"]),
            brierDifference=mean, interval=interval(delta),
            passes=n>=.25*possible and teams>=3 and mean is not None and mean<=-.05, games=games)
    save(OUT/"validation.json",values)
    for side, metrics in values.items():
        print(side,{k:v for k,v in metrics.items() if k!="games"})


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit-only",action="store_true")
    args=parser.parse_args()
    with compute_slot("Qualify the Greek Gift opening book on independent v30 private histories"):
        main(args.fit_only)
