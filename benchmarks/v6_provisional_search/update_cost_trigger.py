"""Score a private, cost-based helper trigger on the predeclared frozen V6 seats."""
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_provisional_search.deployable_trigger import eligible, DESIGN, FROZEN, read, sha, trace

NAME = "sketch5-v6-survival-exchange-2026-11-21-v1"
RULE = Path(__file__).with_name("update_cost_trigger.md")
OUT = ROOT/"results/local-v6-private-update-forecast-2026-11-21-v1.json"


def forecast(older, previous, floor):
    for row in (older,previous):
        if row.get("decisionSource")!="search" or row.get("backlog")!=0:
            return None
    if (previous.get("positions",0)<floor or older.get("positions",0)<=0 or
            "reserveAttempts" not in older or previous.get("reserveAttempts")!=older["reserveAttempts"] or
            previous.get("beliefSeconds",-1)<0):
        return None
    return previous["beliefSeconds"]*previous["positions"]/older["positions"]


def first_case(folder, spec, rule):
    side = "white" if spec["color"]=="black" else "black"
    idx = int(side=="black")
    cmd = read(folder/"receipt.json")["commands"][idx]
    assert cmd[cmd.index("--brain")+1].endswith("/"+FROZEN)
    own = trace(folder,side)
    with gzip.open(folder/"replay.json.gz","rt") as log:
        frames = json.load(log)["frames"]
    turns = (len(frames)-idx)//2
    assert set(range(1,turns+1))-own.keys() <= {turns}
    entry = {"old":None,"union":None}
    first_risk = None
    for t in range(2,turns+1):
        bank = frames[2*(t-1)+idx]["clocks"][idx]
        old = eligible(own.get(t-1,{}),bank,rule)
        estimate = forecast(own.get(t-2,{}),own.get(t-1,{}),rule["previousFocalPositionsAtLeast"])
        cost_warning = estimate is not None and estimate>=bank-min(2.,bank*.25)
        if cost_warning and first_risk is None:
            first_risk = dict(turn=t,bank=bank,projected=estimate,parents=own[t-1]["positions"])
        for arm,trigger in (("old",old),("union",old or cost_warning)):
            if trigger and entry[arm] is None:
                entry[arm] = t
    deadline = min((t for t,r in own.items() if r["decisionSource"]=="deadline"),default=None)
    return dict(id=spec["id"],family=spec["seed"],side=side,entry=entry,firstRisk=first_risk,
                deadline=deadline,missingFinal=turns>0 and turns not in own)


def score(rows):
    result = {}
    for key in ("old","union"):
        caught, missed = [], []
        for r in rows:
            if r["deadline"] is None:
                continue
            t = r["entry"][key]
            (caught if t is not None and t<=r["deadline"] else missed).append(r["id"])
        result[key] = dict(enrolled=sum(r["entry"][key] is not None for r in rows),
                           caught=caught,missed=missed)
    extra = set(result["union"]["caught"])-set(result["old"]["caught"])
    families = {r["family"] for r in rows if r["id"] in extra}
    extra_games = result["union"]["enrolled"]-result["old"]["enrolled"]
    earlier = sum(r["entry"]["old"] is not None and r["entry"]["union"]<r["entry"]["old"] for r in rows)
    return dict(arms=result,extraCaught=sorted(extra),extraFamilies=sorted(families),earlier=earlier,
                extraGames=extra_games,missingFinal=sum(r["missingFinal"] for r in rows),
                qualifiesForLiveComparison=len(families)>=2 and extra_games<=8*len(extra))


def main():
    source = ROOT/"results"/NAME
    roster = read(source/"match-fixtures.json")
    summary = read(source/"match-summary.json")
    assert len(roster)==len({r["id"] for r in roster})==200
    assert len({r["seed"] for r in roster})==25 and sum(p["games"] for p in summary["arms"].values())==200
    rows = [first_case(source/"match"/s["id"],s,read(DESIGN)["enrollment"]) for s in roster]
    with OUT.open("x") as out:
        json.dump(dict(protocol=sha(RULE),source=sha(Path(__file__)),roster=sha(source/"match-fixtures.json"),
                       summary=score(rows),cases=rows),out,indent=2)
        out.write("\n")


if __name__=="__main__":
    with compute_slot("Score the prospective private cost forecast"):
        main()
