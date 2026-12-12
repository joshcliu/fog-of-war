"""Cross-check archived rollout rankings against fresh seeds, defenders and hidden worlds."""

import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean


PLAN = Path("benchmarks/plans/local-continuation-transfer-2026-11-15-v1.json")
OPPONENTS = ("release", "misty-resolve")


def read(path):
    return json.loads(Path(path).read_bytes())


def load_study(study):
    folder = Path("results") / study
    protocol = read(folder / "protocol.json")
    rows = read(folder / "rows.json")
    audit = read(folder / "independent-review.json")
    assert len(rows) == audit["branches"] == len(protocol["jobs"])
    assert Counter(row["reason"] for row in rows) == audit["reasons"]
    outcomes = defaultdict(dict)
    receipts = defaultdict(set)
    for row in rows:
        assert row["status"] == "complete" and row["reason"] in ("King capturable", "Threefold repetition")
        job = row["job"]
        assert job == protocol["jobs"][job["index"]]
        index = job["parent"]
        case = protocol["cases"][str(index)]
        key = (job["opponent"], job["repeat"], job["action"])
        assert key not in outcomes[index]
        point = {"0-1": 0, "1/2-1/2": 0.5, "1-0": 1}[row["result"]]
        outcomes[index][key] = (point if case["side"] == "white" else 1 - point, job["seed"])
        receipts[index].add(row["receipt"][case["side"]]["history"])
    cooked = []
    for case in protocol["cases"].values():
        index = case["index"]
        scores = outcomes[index]
        assert len(scores) == 8 and len(receipts[index]) == 1
        for opponent in OPPONENTS:
            for repeat in (0, 1):
                assert scores[opponent, repeat, 0][1] == scores[opponent, repeat, 1][1]
            assert scores[opponent, 0, 0][1] != scores[opponent, 1, 0][1]
        if "sibling" not in case:
            source = case.get("folder") or f"results/{case['cohort']}/{case['originGame']}/game"
            frames = read(Path(source) / "replay.json")["frames"]
            assert frames[case["ply"] + 1]["move"] == case["actions"][0]
        cooked.append((case, scores, next(iter(receipts[index])), study))
    return cooked


def contrast(training, testing):
    train_case, source, own_history, study = training
    test_case, target, test_history, _ = testing
    assert own_history == test_history and train_case["actions"] == test_case["actions"]
    assert train_case["side"] == test_case["side"] and train_case["ply"] == test_case["ply"]
    result = {}
    for group in ("crossOpponent", "sameOpponent"):
        samples = []
        for i, opponent in enumerate(OPPONENTS):
            test_opponent = OPPONENTS[1 - i] if group == "crossOpponent" else opponent
            for rep in (0, 1):
                alt = int(source[opponent, rep, 1][0] > source[opponent, rep, 0][0])
                native, target_seed = target[test_opponent, 1 - rep, 0]
                assert target_seed != source[opponent, rep, 0][1]
                alternate = target[test_opponent, 1 - rep, 1][0]
                samples.append((alt, native, alternate, alternate if alt else native))
        result[group] = dict(zip(("switchRate", "native", "alwaysAlt", "policy"), map(mean, zip(*samples))))
    return dict(study=study, seed=train_case["originSeed"], game=train_case["originGame"],
                ply=train_case["ply"], moves=train_case["actions"], stats=result)


def summary(rows):
    out = {}
    for k in ("crossOpponent", "sameOpponent"):
        records = [r["stats"][k] for r in rows]
        scores = {key: mean(r[key] for r in records) for key in records[0]}
        rng = random.Random(150126)
        deltas = [[r["policy"] - r[control] for r in records] for control in ("native", "alwaysAlt")]
        gains = [[], []]
        for _ in range(20000):
            indices = rng.choices(range(len(rows)), k=len(rows))
            for gain, delta in zip(gains, deltas):
                gain.append(sum(delta[i] for i in indices) / len(indices))
        for control, gain, delta in zip(("native", "alwaysAlt"), gains, deltas):
            gain.sort()
            scores[control + "Comparison"] = dict(gain=mean(delta), interval=[gain[499], gain[19499]])
        out[k] = scores
    return out


def main():
    plan = read(PLAN)
    for p, digest in plan["pins"].items():
        assert hashlib.sha256(Path(p).read_bytes()).hexdigest() == digest, p
    main_cases = defaultdict(list)
    siblings = defaultdict(dict)
    for study in plan["studies"]:
        for item in load_study(study):
            case = item[0]
            if "sibling" in case:
                assert case["sibling"] not in siblings[case["originSeed"]]
                siblings[case["originSeed"]][case["sibling"]] = item
            else:
                salt = f"ct1:{study}:{case['index']}".encode()
                main_cases[case["originSeed"]].append((hashlib.sha256(salt).digest(), item))
    pooled = []
    for choices in main_cases.values():
        item = min(choices, key=lambda pair: pair[0])[1]
        pooled.append(contrast(item, item))
    shifted = [contrast(pair[True], pair[False]) for pair in siblings.values()]
    assert len(shifted) == 8
    panels = {"factual": summary(pooled), "sibling": summary(shifted)}
    within = {study: summary([r for r in pooled if r["study"] == study]) for study in plan["studies"][:-1]}
    clear = all(panel["crossOpponent"][ctrl + "Comparison"]["interval"][0] > 0
                for panel in panels.values() for ctrl in ("native", "alwaysAlt"))
    passed = clear and sum(s["crossOpponent"]["nativeComparison"]["gain"] > 0 for s in within.values()) >= 2
    report = dict(mainFamilies=len(pooled), siblingFamilies=len(shifted), panels=panels,
                  cohortSizes=Counter(r["study"] for r in pooled), byArchive=within,
                  gate=passed, records={"factual": pooled, "sibling": shifted},
                  protocolSha=hashlib.sha256(PLAN.read_bytes()).hexdigest(),
                  codeSha=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    output = Path(plan["output"])
    output.mkdir(exist_ok=True)
    with (output / "report.json").open("x") as fp:
        json.dump(report, fp, indent=2)
        fp.write("\n")
    print(json.dumps({key: report[key] for key in ("mainFamilies", "siblingFamilies", "panels", "gate")}, indent=2))


if __name__ == "__main__":
    main()
