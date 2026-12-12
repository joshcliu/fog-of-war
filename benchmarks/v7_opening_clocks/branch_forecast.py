"""Predict the two private observations following a chosen opening move."""
from collections import Counter, defaultdict
from hashlib import sha256
import gzip
import json
import random
from pathlib import Path
from statistics import mean

from benchmarks.greek_gift_model.qualify_opening import DATA, ROOT, compute_slot, read, save

PLAN = Path(__file__).with_name("branch_forecast_protocol.json")
OUTPUT = ROOT / "results" / read(PLAN)["id"]
TRAIN = ROOT / "results/sketch5-v6-tactical-sampler-200-2026-11-21-v1"
TEST = ROOT / "results/sketch5-v7-reserve-independent-2026-11-22-v1"
END = "terminal"


def patch(before, after):
    assert len(before) == len(after) == 64
    return "".join(f"{i:02d}{new}" for i, (old, new) in enumerate(zip(before, after)) if old != new)


def examples(frames, side, failed):
    seat = int(side == "black")
    history = sha256(side.encode())
    for ply, frame in enumerate(frames[:16]):
        history.update(frame[side].encode())
        if ply % 2 != seat or ply + 1 >= len(frames):
            continue
        move = frames[ply+1]["move"]
        history.update(("/" + move + "/").encode())
        turn = ply // 2 + 1
        if turn not in (2, 4, 6, 8):
            continue
        action = (side, turn, move)
        keys = [action, (*action, frame[side]), (*action, history.hexdigest())]
        # A technical stop right at the endpoint leaves its next decision censored.
        if failed and ply + 3 >= len(frames):
            yield keys, None
        elif ply + 3 >= len(frames):
            yield keys, END
        else:
            middle, following = frames[ply+1][side], frames[ply+2][side]
            yield keys, patch(frame[side], middle) + "/" + patch(middle, following)


class Forecast:
    def __init__(self):
        self.rows = [defaultdict(Counter) for _ in range(3)]

    def observe(self, frames, side, failed):
        for keys, label in examples(frames, side, failed):
            if label is not None:
                for counts, key in zip(self.rows, keys):
                    counts[key][label] += 1

    def predict(self, keys):
        distribution = {}
        ranked = []
        support = []
        for level, key in zip(self.rows, keys):
            counts = level.get(key, {})
            n = sum(counts.values())
            support.append(n)
            if n:
                if distribution:
                    distribution = {label: (counts.get(label, 0) + 4 * distribution.get(label, 0)) / (n + 4)
                                    for label in counts.keys() | distribution.keys()}
                else:
                    distribution = {label: count / n for label, count in counts.items()}
            ranked.append(sorted(distribution, key=lambda label: (-distribution[label], label))[:3])
        leader = ranked[-1][0] if ranked[-1] else None
        use = max(support[1:]) >= 6 and leader not in (None, END) and distribution[leader] >= .50
        return ranked[0], ranked[-1], support, use


def trajectory(game):
    return sha256(" ".join(f["move"] for f in game["frames"][1:]).encode()).hexdigest()


def linux_games(root, arm):
    for s in read(root / "match-roster.json"):
        if s["arm"] != arm:
            continue
        folder = root / "match" / s["id"]
        assert s == read(folder / "spec.json")
        raw = (folder / "replay.json.gz").read_bytes()
        game = json.loads(gzip.decompress(raw))
        cmd = read(folder / "receipt.json")["commands"][int(s["color"] == "black")]
        assert "FOW_TACTICAL32=tactical" in cmd and game["id"] == s["id"]
        assert game["timeControl"] == {"baseSeconds":180, "incrementSeconds":2}
        yield s, game, sha256(raw).hexdigest()


def rates(games):
    def rate(name):
        scored = [sum(r[name] for r in g["rows"]) / len(g["rows"]) for g in games if g["rows"]]
        return mean(scored) if scored else None
    keys = ("base1","base3","combined1","combined3","public1","public3","historySeen",
            "knownAction","enabled")
    counts = [r for g in games for r in g["rows"]]
    enabled = [r for r in counts if r["enabled"]]
    return dict(games=len(games), decisions=len(counts), **{k:rate(k) for k in keys},
                eligible=len(enabled), precision=mean(r["combined1"] for r in enabled) if enabled else None)


def interval(groups):
    buckets = []
    for games in groups:
        by_seed = defaultdict(list)
        for game in games:
            by_seed[game["seed"]].append(game)
        strata = []
        for family in by_seed.values():
            stat = rates(family)
            if stat["decisions"]:
                strata.append((stat["combined1"] - stat["base1"], sum(bool(g["rows"]) for g in family)))
        buckets.append(strata)
    rng = random.Random(2473691001)
    draws = []
    for _ in range(5000):
        diffs = []
        for bucket in buckets:
            sample = rng.choices(bucket, k=len(bucket))
            diffs.append(sum(v*n for v,n in sample) / sum(n for _,n in sample))
        draws.append(mean(diffs))
    draws.sort()
    return [draws[124], draws[4874]]


def main():
    OUTPUT.mkdir(exist_ok=False)
    save(OUTPUT / "protocol.json", read(PLAN))
    public, combined = Forecast(), Forecast()
    selected = {r["id"]:r for r in read(DATA / "selection.json")}
    seen, public_ids = set(), set()
    for ref in read(DATA / "manifest.json")["games"]:
        m = selected[ref["id"]]
        gg = "white" if m["white"] == "Greek Gift" else "black"
        if m[gg+"Version"] not in (25,27,28,29):
            continue
        data = (ROOT / ref["path"]).read_bytes()
        assert sha256(data).hexdigest() == ref["sha256"]
        game = json.loads(data)
        assert game["id"] == ref["id"] and game[gg] == "Greek Gift" and game[gg+"Version"] == m[gg+"Version"]
        public_ids.add(game["id"])
        seen.add(trajectory(game))
        technical = bool(game.get("failedSide") or game["reason"] in ("Time forfeit", "Bot stopped responding"))
        for side in ("white", "black"):
            public.observe(game["frames"], side, technical)
    assert len(public_ids) == 4988
    for i, table in enumerate(public.rows):
        for key, count in table.items():
            combined.rows[i][key] = count.copy()
    seeds = set()
    training = []
    for s, game, digest in linux_games(TRAIN, "tactical"):
        combined.observe(game["frames"], s["color"], game.get("failedSide"))
        seen.add(trajectory(game))
        seeds.add(s["seed"])
        training.append([game["id"],digest])
    assert len(training) == 200
    all_games = []
    for s, game, digest in linux_games(TEST, "off"):
        assert s["seed"] not in seeds and game["id"] not in public_ids
        rows = []
        censored = 0
        for keys, label in examples(game["frames"], s["color"], game.get("failedSide")):
            if label is None:
                censored += 1
                continue
            simple, ctx, support, use = combined.predict(keys)
            _, pub, _, _ = public.predict(keys)
            row = dict(turn=keys[0][1], action=keys[0][2], label=label, enabled=use,
                       support=support, historySeen=support[-1]>0, knownAction=bool(simple))
            for name, choice in (("base", simple), ("combined", ctx), ("public", pub)):
                row[name+"1"] = label in choice[:1]
                row[name+"3"] = label in choice
                row[name+"Top"] = choice[:1]
            rows.append(row)
        all_games.append(dict(id=game["id"],seed=s["seed"],side=s["color"],opponent=s["opponent"],
                              digest=digest,duplicate=trajectory(game) in seen,censored=censored,rows=rows))
    assert len(all_games) == 144 and len({g["id"] for g in all_games}) == 144
    panels = {o:[g for g in all_games if g["opponent"]==o and not g["duplicate"]] for o in ("v4","v6","v7")}
    summaries = {o:rates(games) for o,games in panels.items()}
    new = ("v4","v7")
    differences = [summaries[o]["combined1"]-summaries[o]["base1"] for o in new]
    bounds = interval([panels[o] for o in new])
    advance = (mean(differences)>=.05 and min(differences)>=0 and bounds[0]>0
               and all(summaries[o]["enabled"]>=.20 and (summaries[o]["precision"] or 0)>=.50 for o in new))
    save(OUTPUT / "games.json", all_games)
    result = dict(advance=advance, training=dict(public=len(public_ids),native=training), summary=summaries,
                  excludedDuplicates=sum(g["duplicate"] for g in all_games), censored=sum(g["censored"] for g in all_games),
                  unseenStyleGain=mean(differences), interval=bounds, protocol=sha256(PLAN.read_bytes()).hexdigest(),
                  code=sha256(Path(__file__).read_bytes()).hexdigest(), manifest=sha256((DATA/"manifest.json").read_bytes()).hexdigest())
    save(OUTPUT / "result.json", result)
    print(json.dumps({k:v for k,v in result.items() if k!="training"},indent=2))


if __name__ == "__main__":
    with compute_slot(read(PLAN)["id"]):
        main()
