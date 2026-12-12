"""Hold the opponent's latent repertoire fixed across the legal histories of a game."""
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from statistics import mean

from benchmarks.greek_gift_model import trajectory_posterior as base
from benchmarks.v7_behavioral_prior.compile_table import packet

DESIGN = Path(__file__).with_name("persistent_repertoire_protocol.json")
OUT = base.ROOT / "results" / base.read(DESIGN)["id"]
FIELD = base.ROOT / "results/sketch5-v7-opening-credit-field-2026-11-22-v1"
ENTRY = base.ROOT / "results/local-v7-behavioral-entry-2026-11-22-v1"
LARGER = base.ROOT / "results/local-v7-trajectory-roots-2026-11-22-v1"
COLORS = ("white", "black")


def rank(text):
    return sha256(("persistent-repertoire-v1|" + text).encode()).hexdigest()


def other(side):
    return "black" if side == "white" else "white"


def fit(selection, refs):
    pools = defaultdict(list)
    for row in selection:
        greek = "white" if row["white"] == "Greek Gift" else "black"
        if row[greek + "Version"] in (25, 27, 28, 29):
            for side in COLORS:
                pools[row[side], side].append(row["id"])
    sizes = {team: min(len(set(pools[team, s])) for s in COLORS) for team, _ in list(pools)}
    teams = sorted((t for t in sizes if sizes[t] >= 24), key=lambda t: (-sizes[t], t))[:12]
    counts = {}
    games, openings = {}, set()
    for team in teams:
        counts[team] = {}
        for side in COLORS:
            counts[team][side] = [Counter() for _ in range(10)]
            ids = sorted(set(pools[team, side]), key=rank)[:96]
            for gid in ids:
                ref = refs[gid]
                path = base.ROOT / ref["path"]
                assert base.hash_file(path) == ref["sha256"]
                game = base.read(path)
                assert game["id"] == gid and game[side] == team
                frames = game["frames"]
                for turn, f in enumerate(frames[1 + int(side == "black"):21:2]):
                    counts[team][side][turn][f["move"]] += 1
                openings.add(base.opening(frames))
                games.setdefault(gid, {})[side] = team
    assert len(teams) >= 2
    base.save(OUT / "fit.json", {"teams": teams, "games": games, "counts": counts})
    return teams, counts, set(games), openings


def path_weights(steps):
    """Each step lists the probabilities of the hypothesized move under each team."""
    return mean(math.prod(column) for column in zip(*steps, strict=True)), math.prod(map(mean, steps))


def posterior(histories, side, teams, counts, policy):
    totals = {name: Counter() for name in ("persistent", "redraw", "model", "legal", "placement")}
    actor = other(side)
    for h in histories:
        stream = base.Stream(actor)
        baseline = legal = 1.
        steps = []
        for idx, t in enumerate(h["turns"]):
            feat = None
            for view in t["views"]:
                assert feat is None
                feat = stream.observe(view, 180.)
            assert feat["legal"] == t["legal"]
            menu, action = t["legal"], t["action"]
            uniform = 1 / len(menu)
            probabilities = policy(json.dumps(feat, sort_keys=True))
            normalizer = sum(probabilities.values())
            b = (probabilities[action] / normalizer + uniform) / 2
            baseline *= b
            legal *= uniform
            step = []
            for team in teams:
                distribution = counts[team][actor][idx]
                observed = sum(distribution[m] for m in menu)
                smoothed = (distribution[action] + 12 * b) / (observed + 12)
                step.append((smoothed + b) / 2)
            steps.append(step)
            stream.record(action)
        persistent, redraw = path_weights(steps)
        board = h["placement"]
        for key, value in (("persistent", persistent), ("redraw", redraw), ("model", baseline), ("legal", legal)):
            totals[key][board] += value
        totals["placement"][board] = 1.
    result = {k: {b: x / sum(m.values()) for b, x in m.items()} for k, m in totals.items()}
    assert all(all(x > 0 for x in dist.values()) and abs(sum(dist.values()) - 1) < 1e-10 for dist in result.values())
    return result


def predict():
    selection = base.read(base.DATA / "selection.json")
    refs = {r["id"]: r for r in base.read(base.DATA / "manifest.json")["games"]}
    teams, counts, excluded, fit_lines = fit(selection, refs)
    for item in base.read(base.INVENTORY)["games"]:
        excluded.add(item["id"])
        fit_lines.add(base.opening(base.frames_at(base.ROOT / item["path"])))
    for directory in (base.OUT, LARGER):
        excluded.update(r["id"] for r in base.read(directory / "predictions.json")["rows"])
    excluded.update(r["id"] for r in base.read(ENTRY / "roster.json"))
    pools = defaultdict(list)
    for row in selection:
        greek = "white" if row["white"] == "Greek Gift" else "black"
        version = row[greek + "Version"]
        if version not in (30, 33) or row["id"] in excluded:
            continue
        panel, side = ("Greek Gift v33", other(greek)) if version == 33 else ("top-30 field", greek)
        ref = refs[row["id"]]
        pools[panel, side].append((row["id"], base.ROOT / ref["path"], row[other(side)], ref["sha256"]))
    for row in base.read(FIELD / "match-roster.json"):
        path = FIELD / "match" / row["id"] / "replay.json.gz"
        if row["arm"] == "ordinary" and row["id"] not in excluded and path.is_file():
            pools["Sketch5", row["color"]].append((row["id"], path, row["opponent"], None))
    assert len(pools) == 6
    pools = {k: iter(sorted(cases, key=lambda c: rank(c[0]))) for k, cases in pools.items()}
    net = base.Prior(base.MODEL)
    @lru_cache(maxsize=8192)
    def policy(key):
        return net(json.loads(key))
    used, rows, skips = set(), [], Counter()
    for _ in range(16):
        for (panel, side), candidates in sorted(pools.items()):
            for gid, path, opponent, expected in candidates:
                frames = base.frames_at(path)
                line = base.opening(frames)
                if len(frames) < 10 or line in used:
                    skips[panel + "/shortOrRepeated"] += 1
                    continue
                views, own = packet(frames, side, 20)
                candidate = base.exact_paths(gid, side, views, own)
                if candidate is None:
                    skips[panel + "/noCompleteAmbiguity"] += 1
                    continue
                ply, hs = candidate
                digest = base.hash_file(path)
                assert expected is None or expected == digest
                rows.append(dict(id=gid, panel=panel, side=side, opponent=opponent, view=views[ply],
                                 path=str(path.relative_to(base.ROOT)), sha=digest, opening=line,
                                 novel=line not in fit_lines, ply=ply, histories=len(hs),
                                 mass=posterior(hs, side, teams, counts, policy)))
                used.add(line)
                break
    assert len(rows) == len(used) == len({r["id"] for r in rows})
    base.save(OUT / "predictions.json", dict(rows=rows, skipped=skips, protocol=base.hash_file(DESIGN),
              model=base.hash_file(base.MODEL), fit=base.hash_file(OUT/"fit.json"),
              code=base.hash_file(Path(__file__)), enumerator=base.hash_file(base.ENUM)))


def compare(rows, comparator):
    strata = [[r["scores"]["persistent"]["logMass"] - r["scores"][comparator]["logMass"]
               for r in rows if r["side"] == side] for side in COLORS]
    rng = random.Random(2684300001)
    if not rows:
        return None
    sample = sorted(mean(x for s in strata for x in rng.choices(s, k=len(s))) for _ in range(4000))
    return {"gain": mean(x for s in strata for x in s), "paired95": [sample[99], sample[3899]]}


def grade():
    sealed = OUT / "predictions.json"
    rows = [dict(base.grade(row), panel=row["panel"], novel=row["novel"]) for row in base.read(sealed)["rows"]]
    assert all(s["logMass"] is not None for row in rows for s in row["scores"].values())
    panels = {}
    for label in ("Greek Gift v33", "top-30 field", "Sketch5"):
        subset = [r for r in rows if r["panel"] == label]
        comparisons = {key: compare(subset, key) for key in ("redraw", "model")}
        colors = {s: sum(r["side"] == s for r in subset) for s in COLORS}
        passed = len(subset) >= 12 and min(colors.values()) >= 4 and all(
            c["gain"] >= .05 and c["paired95"][0] > 0 for c in comparisons.values())
        panels[label] = dict(games=len(subset), colors=colors, comparisons=comparisons, passes=passed)
    novel = [r for r in rows if r["novel"]]
    held = compare(novel, "redraw")
    passed = all(p["passes"] for p in panels.values()) and held is not None and held["gain"] > 0
    base.save(OUT / "graded.json", rows)
    result = dict(panels=panels, novel=dict(games=len(novel), comparison=held), advance=bool(passed),
                  predictions=base.hash_file(sealed), graded=base.hash_file(OUT / "graded.json"))
    base.save(OUT / "result.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    with base.compute_slot("Test persistent opponent styles on exact private opening beliefs"):
        assert path_weights([[.8, .2]]) == (.5, .5)
        p, q = path_weights([[.8, .2], [.8, .2]])
        assert abs(p - .34) < 1e-12 and q == .25
        OUT.mkdir(exist_ok=True)
        base.save(OUT / "protocol.json", base.read(DESIGN))
        assert base.hash_file(base.ENUM) == base.read(base.OFFERS / "cases.json")["binary"]
        if not (OUT / "predictions.json").exists():
            predict()
        grade()
