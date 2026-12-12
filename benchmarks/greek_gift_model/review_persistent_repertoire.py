"""Check whether knowing the opponent's team would make the fitted repertoire useful."""
from collections import Counter, defaultdict
from functools import lru_cache
import json
import math
from statistics import mean

from benchmarks.greek_gift_model import persistent_repertoire as study
from benchmarks.greek_gift_model import trajectory_posterior as base
from benchmarks.v7_behavioral_prior.compile_table import packet


def team_forecasts(row, fit, policy):
    path = base.ROOT / row["path"]
    assert base.hash_file(path) == row["sha"]
    views, own = packet(base.frames_at(path), row["side"], row["ply"])
    ply, histories = base.exact_paths(row["id"], row["side"], views, own)
    assert ply == row["ply"] and len(histories) == row["histories"]
    actor = study.other(row["side"])
    joint = {t: Counter() for t in fit["teams"]}
    for h in histories:
        stream = base.Stream(actor)
        weights = dict.fromkeys(fit["teams"], 1.)
        for idx, event in enumerate(h["turns"]):
            for view in event["views"]:
                feature = stream.observe(view, 180.)
            action = event["action"]
            menu = event["legal"]
            assert menu == feature["legal"]
            counts = policy(json.dumps(feature, sort_keys=True))
            baseline = (counts[action] / sum(counts.values()) + 1 / len(menu)) / 2
            for team in weights:
                f = fit["counts"][team][actor][idx]
                n = sum(f.get(m, 0) for m in menu)
                weights[team] *= (baseline + (f.get(action, 0) + 12 * baseline) / (12 + n)) / 2
            stream.record(action)
        for team, w in weights.items():
            joint[team][h["placement"]] += w
    z = sum(sum(v.values()) for v in joint.values())
    mixed = {b: sum(v[b] for v in joint.values()) / z for b in row["mass"]["persistent"]}
    assert all(abs(v - mixed[b]) < 1e-9 for b, v in row["mass"]["persistent"].items())
    return {t: {"styleMass": sum(v.values()) / z, "placements": {b: w / sum(v.values()) for b, w in v.items()}}
            for t, v in joint.items()}


def main():
    out = study.OUT
    frozen = base.read(out / "predictions.json")
    fit = base.read(out / "fit.json")
    model = base.Prior(base.MODEL)
    @lru_cache(maxsize=8192)
    def policy(key):
        return model(json.loads(key))
    forecasts = {r["id"]: team_forecasts(r, fit, policy) for r in frozen["rows"]}
    base.save(out / "all-style-forecasts.json", forecasts)
    graded = {r["id"]: r for r in base.read(out / "graded.json")}
    by_panel = defaultdict(list)
    examples = []
    for row in frozen["rows"]:
        team = row["opponent"]
        if team not in fit["teams"]:
            continue
        gid = row["id"]
        truth = graded[gid]["truth"]
        p = forecasts[gid][team]
        item = dict(game=gid, team=team, side=row["side"], ply=row["ply"], trueBoard=truth,
                    identityLogGain=math.log(len(fit["teams"]) * p["styleMass"]), teamMass=p["styleMass"],
                    knownTeam=p["placements"][truth], unknownTeam=row["mass"]["persistent"][truth])
        item["boardLogGain"] = math.log(item["knownTeam"] / item["unknownTeam"])
        by_panel[row["panel"]].append(item)
        examples.append(item)
    summary = {k: dict(origins=len(rows), teams=len({r["team"] for r in rows}),
                       meanTrueTeamMass=mean(r["teamMass"] for r in rows),
                       meanIdentityLogGain=mean(r["identityLogGain"] for r in rows),
                       meanKnownTeamBoardGain=mean(r["boardLogGain"] for r in rows))
               for k, rows in by_panel.items()}
    base.save(out / "identity-review.json", dict(styleCount=len(fit["teams"]), examples=examples, summary=summary,
        caveat="Post hoc diagnosis on originally sealed games with a matching team name. The game-playing forecast never receives this label; even known identity need not match how a newer bot version plays."))
    print(json.dumps(summary))


if __name__ == "__main__":
    with base.compute_slot("Audit how much information about style the private opening reveals"):
        main()
