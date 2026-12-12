"""Predict Greek Gift's moves using only the acting seat's private history."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import argparse
import fcntl
import json
import math
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.private_stream import export_actor

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "round_one.json").read_bytes())
NAME = "Greek Gift"
PHASES = ("1", "2-6", "7-12", "13+")


def phase(turn):
    if turn == 1:
        return PHASES[0]
    if turn <= 6:
        return PHASES[1]
    return PHASES[2] if turn <= 12 else PHASES[3]


def square(coordinate):
    return (int(coordinate[1]) - 1) * 8 + ord(coordinate[0]) - ord("a")


def examples(replay, side):
    history = sha256(side.encode())
    for i, row in enumerate(export_actor(replay, side), 1):
        f = row["features"]
        for entry in (f["lastOwnMove"], f["previousView"], f["view"]):
            history.update((entry or "_").encode() + b"|")
        view = f["view"]
        labels = []
        for move in f["legal"]:
            src = view[square(move[:2])].lower()
            dst = view[square(move[2:4])].lower()
            labels.append((src, dst, move[4:]))
        yield (side, i, phase(i), history.digest(), f["legal"], labels, row["target"])


class Policy:
    def __init__(self):
        self.exact = defaultdict(Counter)
        self.played = Counter()
        self.available = Counter()
        self.actions = defaultdict(Counter)

    def learn(self, example):
        side, turn, group, history, legal, labels, target = example
        if turn <= 12:
            self.exact[history][target] += 1
        # Pool late turns to keep rare action priors estimable.
        self.actions[(side, min(turn, 13))][target] += 1
        for label, move in zip(labels, legal):
            self.available[(side, group, label)] += 1
            self.played[(side, group, label)] += int(move == target)

    def predict(self, example):
        side, turn, group, history, legal, labels, _ = example
        base = []
        for label in labels:
            key = (side, group, label)
            base.append((1 + self.played[key]) / (20 + self.available[key]))
        mass = sum(base)
        action_counts = self.actions.get((side, min(turn, 13)), {})
        weights = [10 * b / mass + action_counts.get(move, 0) for b, move in zip(base, legal)]
        norm = sum(weights)
        exact = self.exact.get(history, {})
        support = sum(exact.values())
        probabilities = [(4 * w / norm + exact.get(move, 0)) / (4 + support)
                         for w, move in zip(weights, legal)]
        return probabilities, support


def interval(values):
    if not values:
        return None
    rng = random.Random(14327)
    boot = sorted(statistics.fmean(rng.choices(values, k=len(values))) for _ in range(2000))
    return [boot[49], boot[1949]]


def sample(mode):
    if mode == "pilot":
        config = PLAN["historicalPilot"]
        for row in json.loads((ROOT / config["archive"]).read_bytes()):
            split = "train" if row["version"] in config["fit"] else "dev"
            assert split == "train" or row["version"] in config["developmentEvaluation"]
            yield split, row["side"], ROOT / row["file"], row["id"], None
        return
    data = ROOT / PLAN["data"]
    games = {g["id"]: g for g in json.loads((data / "selection.json").read_bytes())}
    manifest = json.loads((data / "manifest.json").read_bytes())
    assert len(manifest["games"]) == len(games) and {r["id"] for r in manifest["games"]} == set(games)
    config = PLAN["fullMonth"]
    for row in manifest["games"]:
        game = games[row["id"]]
        side = "white" if game["white"] == NAME else "black"
        version = game[side + "Version"]
        if version in config["sealedEvaluation"]:
            continue
        split = "train" if version in config["fit"] else "dev"
        assert split == "train" or version in config["developmentEvaluation"]
        yield split, side, ROOT / row["path"], row["id"], row["sha256"]


def run(mode, path):
    greek, field = Policy(), Policy()
    scores = defaultdict(list)
    games_by_seat = Counter()
    exclusions = []
    seen = set()
    for split, side, file, gid, digest in sorted(sample(mode), key=lambda r: r[0] != "train"):
        assert gid not in seen
        seen.add(gid)
        raw = file.read_bytes()
        assert digest is None or sha256(raw).hexdigest() == digest, f"Replay changed: {gid}"
        replay = json.loads(raw)
        assert replay["id"] == gid and replay[side] == NAME
        try:
            own = list(examples(replay, side))
            if split == "train":
                other = "black" if side == "white" else "white"
                opponent = list(examples(replay, other))
        except (AssertionError, ValueError) as error:
            exclusions.append(dict(id=gid, split=split, error=str(error)))
            continue
        games_by_seat[(split, side)] += 1
        if split == "train":
            for row in own:
                greek.learn(row)
            for row in opponent:
                field.learn(row)
            continue
        by_phase = defaultdict(list)
        for row in own:
            group, moves, actual = row[2], row[4], row[6]
            j = moves.index(actual)
            specialized, support = greek.predict(row)
            generic, _ = field.predict(row)
            def hit(p):
                # Split credit on ties without favoring a UCI square.
                return float(p[j] == max(p)) / p.count(max(p))
            by_phase[group].append(dict(
                greekNll=-math.log(specialized[j]), fieldNll=-math.log(generic[j]),
                uniformNll=math.log(len(moves)), greekTop1=hit(specialized), fieldTop1=hit(generic),
                exactSupport=float(support > 0)))
        for group, items in by_phase.items():
            mean = {k: statistics.fmean(item[k] for item in items) for k in items[0]}
            scores[(side, group)].append(dict(**mean, decisions=len(items), id=gid))
    summary = []
    for (side, group), games in sorted(scores.items(), key=lambda r:(r[0][0], PHASES.index(r[0][1]))):
        metric = {k: statistics.fmean(g[k] for g in games) for k in games[0] if k not in ("id","decisions")}
        delta = [g["greekNll"]-g["fieldNll"] for g in games]
        summary.append(dict(side=side, phase=group, games=len(games), decisions=sum(g["decisions"] for g in games),
                            **metric, nllDifference=statistics.fmean(delta), interval=interval(delta)))
    required = [row for row in summary if row["phase"] in ("7-12","13+")]
    output = dict(mode=mode, games={f"{split}-{side}":n for (split, side),n in games_by_seat.items()},
                  exclusions=exclusions, rows=summary, qualified=len(required)==4 and all(r["interval"][1]<0 for r in required),
                  protocolSha256=sha256((HERE/"round_one.json").read_bytes()).hexdigest(),
                  codeSha256=sha256(Path(__file__).read_bytes()).hexdigest())
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as handle:
        json.dump(output, handle, indent=2, allow_nan=False)
        handle.write("\n")
    print(f"{mode}: {len(seen)} games, {len(exclusions)} exclusions, development gate {output['qualified']}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["pilot","month"])
    parser.add_argument("--wait-for-collection", action="store_true",
                        help="Wait for the running collector to release its lock before fitting the monthly archive")
    args = parser.parse_args()
    out = ROOT / "results/greek-gift-move-baseline-2026-11-21" / (args.mode+".json")
    if out.exists():
        raise SystemExit(f"Existing result: {out}")
    if args.wait_for_collection:
        assert args.mode == "month"
        with (ROOT / "data/.public-replay-collection.lock").open("r") as guard:
            print("Waiting for the public archive to finish", flush=True)
            fcntl.flock(guard, fcntl.LOCK_SH)
        if not (ROOT / PLAN["data"] / "manifest.json").is_file():
            raise SystemExit("The replay collector stopped before the manifest was complete.")
    with compute_slot("Greek Gift private move prediction, " + args.mode):
        run(args.mode, out)
