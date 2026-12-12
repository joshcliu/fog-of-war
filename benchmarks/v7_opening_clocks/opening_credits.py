"""Replay a bounded opening search allowance on complete frozen v7 trajectories."""
from pathlib import Path
from statistics import median

from benchmarks.v7_opening_clocks.bank_reserve import PLAN as RESERVE_PLAN, archive
from benchmarks.v7_opening_clocks.phase_profile import MATCH, ROOT, compute_slot, hash_file, read, save

PLAN = Path(__file__).with_name("opening_credit_protocol.json")
ARMS = ("ordinary", "scheduled", "pressure")


def limit(bank):
    return bank - min(2., bank * .25)


def permitted(turn, bank, used, row, recent, arm):
    released = min(12, (turn - 3) // 2)
    if arm == "ordinary" or not 5 <= turn <= 30 or used >= released or bank < 92:
        return False
    if arm == "pressure" and (len(recent) != 3 or not all(recent[:-1])):
        return False
    if row.get("decisionSource") != "search":
        if row.get("empty") or row.get("beliefSeconds", 0.) > 2 and arm == "pressure":
            return False
        return None
    if arm == "pressure" and not recent[-1]:
        return False
    base = min(1., max(.01, (bank - row["beliefSeconds"] - .5) / 2))
    ordinary = row["beliefSeconds"] + row["constructionSeconds"] + .25
    ordinary += 1.1 * max(.001, base - row["samplerSeconds"])
    return bank - ordinary - 2 >= 90.


def path(turns, arm):
    bank, grants, recent, stops = 180., [], [], None
    for turn, t in enumerate(turns, 1):
        assert abs(t["bank"] - 2 * len(grants) - bank) < .0001
        n = t["native"]
        source = n.get("decisionSource", "missing")
        recent = (recent + [source == "search" and n["beliefSeconds"] <= 2])[-3:]
        grant = permitted(turn, bank, len(grants), n, recent, arm)
        event = dict(turn=turn, bank=bank, actualBank=t["bank"], source=source,
                     action=t["move"], actualSeconds=t["elapsed"])
        if grant is None and source != "empty":
            stops = dict(event, reason="unobserved allocation")
            break
        added = 2. * bool(grant)
        if (grants or added) and t["elapsed"] + added > limit(bank):
            stops = dict(event, reason="deadline", newSearch=source == "search" and
                         t["elapsed"] <= limit(t["bank"]), proposedExtra=added)
            break
        bank += 2 - t["elapsed"] - added
        if grant:
            grants.append(turn)
    return dict(grants=grants, stop=stops)


def compare(spec, turns):
    paths = {arm: path(turns, arm) for arm in ARMS}
    end = min([len(turns) + 1] + [p["stop"]["turn"] for p in paths.values() if p["stop"]])
    first, second = (set(paths[a]["grants"]) for a in ("scheduled", "pressure"))
    switched = sorted(t for t in first ^ second if t < end)
    best = None
    for t in range(1, end):
        if turns[t - 1]["elapsed"] <= 5:
            continue
        advantage = 2 * (sum(k < t for k in first) - sum(k < t for k in second))
        if best is None or advantage > best["seconds"]:
            best = dict(turn=t, seconds=advantage, action=turns[t - 1]["move"],
                        actualSeconds=turns[t - 1]["elapsed"])
    return dict(id=spec["id"], paths=paths, changed=switched, cushionBeforeSlowTurn=best)


def summarize(games):
    def metrics(arm):
        paths = [g["paths"][arm] for g in games]
        stops = [p["stop"] for p in paths if p["stop"]]
        return dict(extraSecondsMedian=median(2 * len(p["grants"]) for p in paths),
                    extras=sum(len(p["grants"]) for p in paths),
                    interrupted=sum(e.get("newSearch", False) for e in stops),
                    unobserved=sum(e["reason"] == "unobserved allocation" for e in stops),
                    allStops=len(stops))
    changed = sum(bool(g["changed"]) for g in games)
    arms = {arm: metrics(arm) for arm in ARMS}
    primary = arms["pressure"]
    return dict(games=len(games), changedSchedules=changed, arms=arms,
                gamesHoldingClockBeforeSlowTurn=sum(bool(g["cushionBeforeSlowTurn"] and
                    g["cushionBeforeSlowTurn"]["seconds"] > 0) for g in games),
                qualifies=(primary["interrupted"] + primary["unobserved"] <= .05 * len(games)
                           and changed >= .10 * len(games) and primary["extraSecondsMedian"] >= 16))


def main():
    protocol = read(PLAN)
    natural = archive(MATCH, False)
    external = archive(ROOT / read(RESERVE_PLAN)["externalSource"], True)
    panels = {"v6": [g for g in natural if g[0]["seed"] % 2 == 1],
              **{opp: [g for g in external if g[0]["opponent"] == opp] for opp in ("v4", "v7")}}
    rows = {name: [compare(spec, turns) for spec, turns in entries] for name, entries in panels.items()}
    assert {k: len(v) for k, v in rows.items()} == {"v6": 100, "v4": 48, "v7": 48}
    scores = {k: summarize(v) for k, v in rows.items()}
    out = ROOT / "results" / protocol["id"]
    out.mkdir(exist_ok=True)
    save(out / "paths.json", rows)
    save(out / "result.json", dict(protocol=hash_file(PLAN), source=hash_file(Path(__file__)),
                                  paths=hash_file(out / "paths.json"), panels=scores,
                                  advance=all(s["qualifies"] for s in scores.values())))
    print(scores)


if __name__ == "__main__":
    with compute_slot("Replay scheduled and pressure-aware opening credits against three opponents"):
        main()
