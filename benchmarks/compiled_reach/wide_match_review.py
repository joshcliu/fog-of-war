"""Recount the screen from raw games and inspect the last move before each king loss."""
from collections import Counter
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compiled_reach.wide_matches import activation, audit, summarize
from benchmarks.compiled_reach.wide_linux import ARCHIVE
from benchmarks.continual_search.startup_admission import audit as startup_audit
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.live_belief import study as live
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha


def review(plan):
    out = ROOT/plan["output"]
    assert read(out/"protocol.json") == plan
    remote = read(out/"review.json")
    roster = read(out/"roster.json")["bots"]
    assert sha(out/ARCHIVE) == remote["archive"] == read(out/"qualification.json")["archive"]
    for name, digest in read(out/"pins.json").items():
        if (ROOT/name).is_file():
            assert sha(ROOT/name) == digest, name
    points_by_color = Counter()
    games, endings = [], []
    all_rows = {"wide": [], "release": []}
    for spec in plan["games"]:
        folder = out/"wide"/spec["id"]/"game"
        assert read(folder/"spec.json") == spec
        game = read(folder/"summary.json")
        replay = read(folder/"replay.json")
        assert all(game[k] == v for k,v in spec.items())
        streams = [metrics(folder/(who+".jsonl")) for who in ("candidate","opponent")]
        with patch.object(live, "strict_audit", audit):
            report = live.audited_result(replay, streams, game, [roster["candidate"],roster["frozen"]], plan["clocks"][spec["stage"]])
        original = read(folder/"audit.json")
        assert original["passed"] and all(original[k] == v for k,v in report.items())
        assert read(folder/"activation.json") == activation(streams[0], "wide")
        activation(streams[1], "release")
        sides = [spec["color"], "black" if spec["color"] == "white" else "white"]
        for seat, who, arm in zip(sides, ("candidate","opponent"), ("wide","release")):
            assert read(folder/(who+".launch.json"))["candidate"] == replay[seat] == plan["labels"][arm]
        games.append(game)
        if spec["stage"] != "population":
            continue
        points_by_color[sides[0]] += game["score"]
        for arm, rows in zip(all_rows, streams):
            all_rows[arm].extend(rows)
        if game["reason"] == "King capturable":
            loser = int(game["score"] == 1)
            last = streams[loser][-1]
            event = final_decision(dict(spec, color=sides[loser]), replay["frames"], last)
            event.update(losingBot=["wide","release"][loser], iterations=last["iterations"])
            endings.append(event)
    scores = summarize(plan, games)
    assert all(remote[k] == v for k,v in scores.items())
    starts = startup_audit(sorted(out.glob("wide/*/game/startup-admission.jsonl")), plan["resources"]["startupSlots"])
    assert starts["initializations"] == 2*len(games)
    sides = {}
    for arm, rows in all_rows.items():
        full = [r for r in rows if len(r["roots"]) == (128 if arm == "wide" else 32)]
        sides[arm] = dict(decisions=len(rows), medianDecisionSeconds=median(r["decisionSeconds"] for r in rows),
                          medianFullWidthSeconds=median(r["decisionSeconds"] for r in full) if full else None,
                          guardIncomplete=sum(r["guardIncomplete"] for r in rows),
                          emergencies=sum(r["source"] == "emergency" for r in rows))
    receipt = dict(scores=scores, pointsByColor=dict(points_by_color), startups=starts["initializations"],
                   sides=sides, endings=endings)
    target = out/"independent-review.json"
    if target.exists():
        assert read(target) == receipt
    else:
        save(target, receipt)
    print(scores)


if __name__ == "__main__":
    review(read(sys.argv[1]))
