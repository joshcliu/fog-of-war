"""Retrospective forecast feasibility using the submitted player's private history."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import random
from statistics import mean

from benchmarks.v7_opening_clocks import branch_forecast as archive


PLAN = Path(__file__).with_name("forecast_audit_protocol.json")
ROOT = archive.ROOT
END = ("terminal",)


def starts(frames, side, turns):
    history = sha256(side.encode())
    for ply, frame in enumerate(frames[:2 * max(turns)]):
        history.update(frame[side].encode())
        if ply % 2 != int(side == "black") or ply + 1 >= len(frames):
            continue
        move = frames[ply + 1]["move"]
        history.update(("/" + move + "/").encode())
        turn = ply // 2 + 1
        if turn in turns:
            action = (side, turn, move)
            yield ply, [action, (*action, frame[side]), (*action, history.hexdigest())]


def suffix(frames, ply, side, horizon, failed):
    # Require an actual following own decision, witnessed by its accepted move.
    if ply + 2 * horizon + 1 >= len(frames):
        return None if failed else END
    label = []
    for i in range(horizon):
        start = ply + 2 * i
        if i:
            label.append(frames[start + 1]["move"])
        label.extend(archive.patch(frames[t][side], frames[t + 1][side]) for t in (start, start + 1))
    return tuple(label)


class Counts:
    def __init__(self):
        self.levels = [defaultdict(Counter) for _ in range(3)]

    def observe(self, keys, label):
        if label is not None:
            for level, key in zip(self.levels, keys):
                level[key][label] += 1

    def predict(self, keys):
        probability = {}
        predictions = []
        for level, key in zip(self.levels, keys):
            counts = level.get(key, {})
            n = sum(counts.values())
            if n:
                prior = 4 if probability else 0
                probability = {label: (counts.get(label, 0) + prior * probability.get(label, 0)) / (n + prior)
                               for label in probability.keys() | counts.keys()}
            order = sorted((label for label in probability if label != END), key=lambda x: (-probability[x], x))
            predictions.append((order[:3], sum(probability[x] for x in order[:3])))
        return predictions[0], predictions[-1], keys[2] in self.levels[2]


def technical(game):
    return bool(game.get("failedSide") or game["reason"] in ("Bot stopped responding", "Time forfeit"))


def qualification():
    path = ROOT / "results/sketch5-v8-two-turn-preparation-2026-11-22-v2/contracts-closed.jsonl"
    records = [json.loads(line)["row"] for line in path.read_text().splitlines()]
    assert len(records) == 6 and all(r["spec"]["contract"] for r in records)
    arms = [next(a for a in r["arms"] if a["depth"] == 2) for r in records]
    second = [next(f for f in a["follow"] if f.get("prepHorizon") == 2) for a in arms]
    return dict(cases=len(arms), expandedSecond=sum(a["preparation"]["twoMenus"] for a in arms),
                positiveSecond=sum(f["prepMatched"] for f in second),
                parentsWithPositiveSecond=sum(f["prepMatched"] > 0 for f in second),
                matchedSecondsSecond=sum(f["prepUsedSeconds"] for f in second),
                inputDigest=sha256(path.read_bytes()).hexdigest())


def summarize(rows):
    return dict(n=len(rows), terminal=sum(r["terminal"] for r in rows),
                contextOne=sum(r["contextOne"] for r in rows), contextThree=sum(r["contextThree"] for r in rows),
                baselineOne=sum(r["baselineOne"] for r in rows), baselineThree=sum(r["baselineThree"] for r in rows),
                meanTopThreeMass=mean(r["contextMass"] for r in rows) if rows else None,
                additionalTopThreeHits=sum(r["contextThree"]-r["contextOne"] for r in rows),
                missingConstruction=sum(r["constructionSeconds"] is None and not r["terminal"] for r in rows),
                topOneAndAtLeast100ms=sum(r["contextOne"] and (r["constructionSeconds"] or 0.) >= .1 for r in rows))


def context_gain(rows, opponents):
    strata = []
    for opponent in opponents:
        by_seed = defaultdict(list)
        for r in rows:
            if r["opponent"] == opponent:
                by_seed[r["seed"]].append(r["contextThree"] - r["baselineThree"])
        strata.append([(sum(x), len(x)) for x in by_seed.values()])
    def rate(stratum):
        return sum(v for v, _ in stratum) / sum(n for _, n in stratum)
    rng = random.Random(831067)
    draws = sorted(mean(rate(rng.choices(s, k=len(s))) for s in strata) for _ in range(5000))
    return dict(gain=mean(rate(s) for s in strata), paired95=[draws[124], draws[4874]])


def main():
    plan = archive.read(PLAN)
    out = ROOT / "results" / plan["id"]
    models = {h: Counts() for h in (1, 2)}
    training_seeds, trajectories, sources = set(), set(), {}
    for folder, arm, expected in plan["training"]:
        games = 0
        for s, g, digest in archive.linux_games(ROOT / "results" / folder, arm):
            assert g["id"] not in sources
            sources[g["id"]] = digest
            training_seeds.add(s["seed"])
            trajectories.add(archive.trajectory(g))
            games += 1
            for ply, keys in starts(g["frames"], s["color"], plan["turns"]):
                for h, model in models.items():
                    model.observe(keys, suffix(g["frames"], ply, s["color"], h, technical(g)))
        assert games == expected
    folder, arm, expected = plan["test"]
    field = ROOT / "results" / folder
    rows, exclusions, held_out, traces = [], [], {}, {}
    censored = Counter()
    for s, g, digest in archive.linux_games(field, arm):
        assert g["id"] not in sources and s["seed"] not in training_seeds and g["id"] not in held_out
        held_out[g["id"]] = digest
        if archive.trajectory(g) in trajectories:
            exclusions.append(g["id"])
            continue
        trace = (field / "match" / g["id"] / (s["color"] + ".jsonl.gz")).read_bytes()
        traces[g["id"]] = sha256(trace).hexdigest()
        times = {r["decision"]: r for r in map(json.loads, gzip.decompress(trace).splitlines())}
        for ply, keys in starts(g["frames"], s["color"], plan["turns"]):
            turn = ply // 2 + 1
            for h, model in models.items():
                base, ctx, seen = model.predict(keys)
                label = suffix(g["frames"], ply, s["color"], h, technical(g))
                if label is None:
                    censored[h] += 1
                    continue
                later = times.get(turn + h, {})
                if later and label != END:
                    assert later["move"] == g["frames"][ply + 2 * h + 1]["move"]
                rows.append(dict(id=g["id"], seed=s["seed"], opponent=s["opponent"], side=s["color"],
                                 turn=turn, horizon=h, seen=seen, terminal=label == END,
                                 contextOne=label in ctx[0][:1], contextThree=label in ctx[0],
                                 contextMass=ctx[1], baselineOne=label in base[0][:1], baselineThree=label in base[0],
                                 constructionSeconds=later.get("constructionSeconds") if label != END else None))
    assert len(held_out) == expected and set(plan["opponents"]) == {r["opponent"] for r in rows}
    summary = {}
    for h in models:
        panel = [r for r in rows if r["horizon"] == h]
        summary[h] = dict(all=summarize(panel), censored=censored[h],
                          opponents={o:summarize([r for r in panel if r["opponent"]==o]) for o in plan["opponents"]},
                          unseen=summarize([r for r in panel if not r["seen"]]),
                          seen=summarize([r for r in panel if r["seen"]]), contextGain=context_gain(panel, plan["opponents"]))
    out.mkdir(exist_ok=True)
    archive.save(out / "protocol.json", plan)
    archive.save(out / "sources.json", dict(training=sources, test=held_out, timing=traces))
    archive.save(out / "decisions.json", rows)
    archive.save(out / "result.json", dict(horizons=summary, inputGames=len(held_out), trainingGames=len(sources),
                 duplicateTrajectories=exclusions, qualificationOnly=qualification(),
                 codeDigest=sha256(Path(__file__).read_bytes()).hexdigest(), protocolDigest=sha256(PLAN.read_bytes()).hexdigest()))


if __name__ == "__main__":
    with archive.compute_slot(archive.read(PLAN)["id"]):
        main()
