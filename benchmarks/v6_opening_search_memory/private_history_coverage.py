"""How far do exact private decision histories recur across independent v6 games?"""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
TRAIN = ("common-action", "covered-solve", "entry-chance", "king-horizon", "opponent-response",
         "opportunity-spread", "sibling-scores-matches", "survival-exchange")
TEST = ("learned-root-prior", "misty-issues-8-16")
FROZEN = "/results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain"


def records(cohorts, observe=None):
    for cohort in cohorts:
        folder = ROOT / ("results/sketch5-v6-" + cohort + "-2026-11-21-v1/match")
        files = sorted(folder.glob("control-*/spec.json"))
        assert len(files) == 50
        for f in files:
            spec = json.loads(f.read_bytes())
            side = "black" if spec["color"] == "white" else "white"
            seat = int(side == "black")
            receipt = json.loads((f.parent / "receipt.json").read_bytes())
            argv = receipt["commands"][seat]
            assert argv[argv.index("--brain") + 1].endswith(FROZEN) and receipt["clock"] == [180, 2]
            with gzip.open(f.parent / "replay.json.gz", "rt") as stream:
                frames = json.load(stream)["frames"]
            with gzip.open(f.parent / (side + ".jsonl.gz"), "rt") as stream:
                trace = {r["decision"]: r for r in map(json.loads, stream)}
            key = hashlib.sha256(side.encode())
            decisions = []
            previous = None
            segment = []
            for i, frame in enumerate(frames[:-1]):
                observation = "O" + frame[side]
                key.update(observation.encode("ascii"))
                if observe:
                    segment.append(observation)
                if i % 2 == seat:
                    turn = i // 2 + 1
                    action = frames[i + 1]["move"]
                    row = trace.get(turn)
                    assert row is None or action == row["move"]
                    decisions.append((turn, key.hexdigest(), row.get("searchSeconds", 0.) if row else 0.))
                    if observe:
                        observe(side, turn, key.hexdigest(), previous, tuple(segment))
                        previous = key.hexdigest()
                        segment.clear()
                    own_move = "A" + action + ";"
                    key.update(own_move.encode("ascii"))
                    if observe:
                        segment.append(own_move)
            yield spec["seed"], decisions


def main(path):
    reference = Counter()
    train_seeds = set()
    for seed, decisions in records(TRAIN):
        train_seeds.add(seed)
        reference.update(key for _, key, _ in decisions)
    groups = defaultdict(Counter)
    by_turn = defaultdict(Counter)
    test_seeds = set()
    games = 0
    for seed, decisions in records(TEST):
        assert seed not in train_seeds
        test_seeds.add(seed)
        games += 1
        previous_hit = True
        for turn, key, seconds in decisions:
            hits = reference[key]
            # A matching longer exact transcript must also match its earlier prefix.
            assert previous_hit or hits == 0
            previous_hit = hits > 0
            phase = next(name for end, name in ((4, "1-4"), (8, "5-8"), (16, "9-16"),
                                                (32, "17-32"), (float("inf"), "33+")) if turn <= end)
            for counter in (groups[phase], by_turn[turn]):
                counter.update(turns=1, exact=hits > 0, atLeastFive=hits >= 5, searchSeconds=seconds,
                               secondsOnExact=seconds if hits else 0.)
    result = dict(trainingGames=len(TRAIN)*50, testGames=games, distinctTrainingHistories=len(reference),
                  trainingSeeds=len(train_seeds), testSeeds=len(test_seeds), byOwnTurnBand=groups,
                  byOwnTurn=by_turn, trainingCohorts=TRAIN, testCohorts=TEST)
    with path.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(json.dumps(groups))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
