"""Rebuild the Threat Reply match table and validate the recorded game and package identities."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as startup
from benchmarks.live_belief.study import audited_result
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.threat_reply.build import ARCHIVE
from benchmarks.threat_reply.study import activation, summarize


def review(path):
    plan = read(path)
    output = ROOT / plan["output"]
    official = read(output / "review.json")
    assert read(output / "protocol.json") == plan
    receipt = read(output / "qualification.json")
    assert receipt["fixtures"] and receipt["wire"]["parent"] == receipt["wire"]["off"]
    assert receipt["archive"] == official["archive"] == plan["expectedArchive"] == sha(output / ARCHIVE) == sha(ROOT / "dist" / ARCHIVE)
    pins = read(output / "pins.json")
    assert all(pins[k] == v for k,v in {**plan["hashes"], **plan["remoteHashes"]}.items())
    for name, digest in pins.items():
        if (ROOT / name).is_file():
            assert sha(ROOT / name) == digest, name
    roster = read(output / "roster.json")["bots"]
    cells = defaultdict(Counter)
    scores = defaultdict(dict)
    rows = []
    nstarts = startup(sorted(output.glob("*/*/game/startup-admission.jsonl")), plan["resources"]["startupSlots"])["initializations"]
    for spec in plan["games"]:
        arm, op, side, stage = (spec[k] for k in ("arm","opponent","color","stage"))
        folder = output / arm / spec["id"] / "game"
        result = read(folder / "summary.json")
        replay = read(folder / "replay.json")
        assert read(folder / "spec.json") == spec and all(result[k] == v for k,v in spec.items())
        assert replay[side] == read(folder / "candidate.launch.json")["candidate"] == plan["labels"][arm]
        assert result["failure"] is None
        groups = [metrics(folder / (role+".jsonl")) for role in ("candidate","opponent")]
        cert = audited_result(replay, groups, result, [roster["candidate"],roster[op]], plan["clocks"][stage])
        original = read(folder / "audit.json")
        assert original["passed"] and cert["retainedDeadlineEvents"] == original["retainedDeadlineEvents"]
        counted = activation(groups[0], arm)
        assert counted == read(folder / "activation.json")
        other = "black" if side == "white" else "white"
        assert replay[other] == roster[op]["label"]
        package = {"frozen":"release","live":"live","frontier":"tactical"}.get(op)
        if package:
            assert read(folder / "opponent.launch.json")["candidate"] == plan["labels"][package] == replay[other]
            activation(groups[1], package)
        cell = cells[f"{stage}/{arm}/{op}"]
        cell.update(counted)
        cell.update(games=1, points=result["score"], retainedDeadlines=len(cert["retainedDeadlineEvents"]))
        cell.update({{0:"losses", .5:"draws", 1:"wins"}[result["score"]]:1,side+"Points":result["score"]})
        if stage == "population":
            scores[arm,op][spec["seed"],side] = result["score"]
        rows.append(result)
    totals = summarize(plan,rows)
    assert all(official[k] == v for k,v in totals.items())
    assert len(rows) == official["games"] == 176 and official["failures"] == 0 and nstarts == 352
    rates = {}
    for (arm,op), values in scores.items():
        if arm != "threat":
            continue
        seeds = {s for s,_ in values}
        rates[op] = interval({s:(values[s,"white"] + values[s,"black"])/2 for s in seeds})
        if ("release",op) in scores:
            base = scores["release",op]
            rates[op]["differenceVsRelease"] = interval({s:sum(values[s,c]-base[s,c] for c in ("white","black"))/2 for s in seeds})
    record = dict(summary=totals, games=len(rows), verifiedStarts=nstarts, cells=cells, intervals=rates,
                  archive=receipt["archive"], failures=0, verifiedLocally=sum((ROOT/k).is_file() for k in pins))
    target = output / "independent-review.json"
    if target.exists():
        assert record == read(target)
    else:
        save(target, record)
    print(json.dumps({k:v for k,v in record.items() if k in ("games","summary","verifiedStarts","intervals")}))


if __name__ == "__main__":
    with compute_slot("independently audit Threat Reply matches"):
        review(Path(sys.argv[1]))
