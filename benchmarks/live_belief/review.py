"""Independently verify both packages, all scored games, and the board-exclusion mechanism."""
from collections import Counter, defaultdict
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as admission
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.live_belief.build import ARCHIVE
from benchmarks.live_belief.study import activation, audited_result, summarize
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha


def review(path):
    p = read(path)
    out = ROOT / p["output"]
    qualification = read(out / "qualification.json")
    assert qualification["passed"] and read(out / "protocol.json") == p
    package = sha(out / ARCHIVE)
    assert package == qualification["archive"]
    for n, h in read(out / "pins.json").items():
        if (ROOT / n).is_file():
            assert sha(ROOT / n) == h, n
    assert read(out / "live-oracle.json") == read(ROOT / p["localOracle"])
    assert read(out / "original-oracle.json") == read(out / "disabled-oracle.json")
    cells = defaultdict(Counter)
    scores = defaultdict(dict)
    roster = read(out / "roster.json")["bots"]
    rows, missing, failed, examples, faults = [], [], [], [], []
    for s in p["games"]:
        stage, arm, op = (s[k] for k in ("stage","arm","opponent"))
        root = out / arm / s["id"] / "game"
        if not (root / "summary.json").is_file():
            missing.append(s["id"])
            continue
        g, rp = read(root / "summary.json"), read(root / "replay.json")
        rows.append(g)
        assert read(root / "spec.json") == s and all(g[k] == v for k,v in s.items())
        assert rp[s["color"]] == read(root / "candidate.launch.json")["candidate"] == p["labels"][arm]
        groups = [metrics(root / (n + ".jsonl")) for n in ("candidate", "opponent")]
        cell = cells["/".join((stage, arm, op))]
        cell.update(games=1, points=g["score"], forfeits=int(g["failure"] is not None))
        cell[{0: "losses", .5: "draws", 1: "wins"}[g["score"]]] += 1
        cell[g["reason"]] += 1
        for role, group in zip(("candidate", "opponent"),groups):
            faults.extend(dict(game=s["id"],role=role,ply=r.get("ply"),error=r["error"],source=r.get("source"))
                          for r in group if r.get("error"))
        if not (root / "activation.json").is_file():
            failed.append(dict(game=s["id"], error=read(root/"audit-failure.json") if (root/"audit-failure.json").is_file() else "child process failure"))
            continue
        da = audited_result(rp, groups, g, [roster["candidate"], roster[op]], p["clocks"][stage])
        assert da["retainedDeadlineEvents"] == read(root / "audit.json")["retainedDeadlineEvents"]
        a = activation(groups[0], arm)
        assert a == read(root / "activation.json")
        if op=="frozen":
            assert read(root / "opponent.launch.json")["candidate"] == p["labels"]["release"]
            activation(groups[1], "release")
        cell["activatedGames"] += a.get("excludedOwn",0) + a.get("excludedOpponent",0) > 0
        cell["activatedTurns"] += sum(any(r["liveBelief"][k] for k in ("excludedOwn","excludedOpponent"))
                                     for r in groups[0] if "liveBelief" in r)
        cell.update(a)
        if stage == "population":
            scores[arm,op][s["seed"],s["color"]] = g["score"]
        if stage == "population" and arm == "live" and op == "frozen" and g["reason"] == "King capturable":
            actor = dict(s)
            if g["score"] == 1:
                actor["color"] = "black" if s["color"] == "white" else "white"
            examples.append(dict(candidateScore=g["score"],**final_decision(actor,rp["frames"],groups[int(g["score"])][-1])))
    record = dict(archive=package,plan=sha(path),completed=len(rows),unplayed=missing,failedAudits=failed,
                  terminalDecisions=examples,cells=cells,rawErrorEvents=faults,qualifiedForConfirmation=False)
    if len(rows) == len(p["games"]) and not failed:
        official = read(out / "review.json")
        summary = summarize(p, rows)
        assert all(official[k]==v for k,v in summary.items()) and official["archive"] == package
        startup = admission(sorted(out.glob("*/*/game/startup-admission.jsonl")), p["resources"]["startupSlots"])
        assert startup["initializations"] == 2*len(rows)
        def paired(a,b=None):
            if b is not None: assert a.keys() == b.keys()
            return interval({s:sum(a[s,c]-(b[s,c] if b else 0) for c in ("white","black"))/2 for s,_ in a})
        record.update(qualifiedForConfirmation=summary["eligibleForConfirmation"],summary=summary,
                      directInterval=paired(scores["live","frozen"]),processStarts=startup["initializations"],
                      matchedDifferences={op:paired(scores["live",op], scores["release",op]) for op in ("auxiliary","misty-opening")})
    elif not (out/"failure.json").is_file():
        raise RuntimeError("worker has not published a final review or stopped")
    target = out / "independent-review.json"
    if target.exists(): assert read(target) == record
    else: save(target, record)
    dest = ROOT / "dist" / ARCHIVE
    if dest.exists(): assert sha(dest) == package
    else: os.link(out / ARCHIVE, dest)
    print({k:record.get(k) for k in ("completed","qualifiedForConfirmation","summary","directInterval")})


if __name__ == "__main__":
    with compute_slot("independent player, tournament and replay audit"):
        review(Path(sys.argv[1]))
