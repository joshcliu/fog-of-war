"""Audit the realized points, private counts and single-parent comparisons by seat."""
from collections import Counter
from pathlib import Path

from benchmarks.greek_gift_model.hidden_reply_siblings import DATA, PANEL, hash_file, read
from benchmarks.greek_gift_model.qualify_opening import save


def compare():
    dest = PANEL / "earlier-worlds"
    result = read(dest/"result.json")
    assert hash_file(dest/"labeled.json") == result["labeled"] and hash_file(dest/"private.json") == result["private"]
    siblings = read(PANEL/"hidden-reply-siblings.json")["panels"]
    labeled = read(dest/"labeled.json")
    full = read(dest/"private.json")
    assert len(labeled) == len(full) == 160
    out = {}
    for panel, group in siblings.items():
        paired = {row["id"]:row for row in group["cases"]}
        tally, match = Counter(), Counter()
        examples = []
        for raw, game in zip(full,labeled,strict=True):
            if game["panel"] != panel:
                continue
            assert all(game[k] == raw[k] for k in ("panel","id","side","trace","replay","difference"))
            gid = game["id"]
            path = DATA/"replays"/(gid+".json")
            assert hash_file(path) == game["replay"]
            actual = read(path)
            color = game["side"]
            pts = {"white":{"1-0":1,"0-1":0,"1/2-1/2":.5},"black":{"1-0":0,"0-1":1,"1/2-1/2":.5}}[color][actual["result"]]
            assert pts == game["historicalGamePoints"]
            assert (gid in paired) == bool(game["difference"])
            for role, case in game["cases"].items():
                assert raw["cases"][role] == {k:v for k,v in case.items() if k not in ("actualRiskDifference","outcomes")}
                if "private" in case:
                    joint = case["private"]
                    assert joint["boards"] == case["loggedBoards"] == sum(joint[k] for k in ("neither","both","v7Only","historicalOnly"))
                if role!="endpoint":
                    continue
                s = paired[gid]["endpoint"]
                assert list(s["branches"][s["actual"]]) == case["outcomes"]
                sign = game["difference"]
                assert sign == case["actualRiskDifference"]
                if sign == 1:
                    tally[{0: "historicalLoss", 0.5: "historicalDraw", 1: "historicalWin"}[pts]] += 1
                    tally["observedPointsSaved"] += pts
                else:
                    assert pts == 0
                    tally["reverseSurvivals"] += 1
                if "private" in case:
                    order = joint["v7Only"] - joint["historicalOnly"]
                    other = [v for move,v in s["branches"].items() if move!=s["actual"]]
                    delta = sum(int(v[1]=="loss")-int(v[0]=="loss") for v in other)
                    if other:
                        product = order * delta
                        key = "sameStrict" if product > 0 else "oppositeStrict" if product < 0 else "oneOrBothTied"
                    else:
                        key = "singleChild"
                    match[key] += 1
                examples.append(dict(id=gid,side=color,team=actual[color],opponent=actual["black" if color=="white" else "white"],
                                     hist=case["historical"],v7=case["native"],ply=case["ply"],
                                     difference=sign,observedPoints=pts,remainingPlies=len(actual["frames"])-2-case["ply"],
                                     ending=actual["reason"]))
        assert len(examples)==len(paired)
        out[panel] = dict(tally=tally,netHistoricalPointBounds=[tally["observedPointsSaved"]-tally["reverseSurvivals"],
                           tally["observedPointsSaved"]],earlyVsLastMoveRankings=match,examples=examples)
    save(dest/"independent-audit.json",dict(panels=out,scope="Selected earliest asymmetric immediate losses on already reached positions; historical continuation when it survived; reverse surviving returns bounded between zero and one. Excludes positions where both survived.",code=hash_file(Path(__file__))))
    print({k:(v["tally"],v["netHistoricalPointBounds"],v["earlyVsLastMoveRankings"]) for k,v in out.items()})


if __name__=="__main__":
    compare()
