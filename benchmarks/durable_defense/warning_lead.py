"""A frozen immediate-danger warning as an early alarm one own move before a loss."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.defensive_time.probe import warning
from benchmarks.durable_defense.register import COHORTS
from benchmarks.submission_composition.study import read,save


def main():
    base=ROOT/"results/local-durable-defense-lead-2026-11-15-v1"
    base.mkdir(exist_ok=False)
    save(base/"design.json",dict(cohorts=COHORTS,rationale="Descriptive timing after the branch review; no new fitted rule.",
        rule="On every own turn that actually reaches another own decision, record the existing native danger warning on the current move. Target is an actual loss by king capture at the immediately following own decision. Deduplicate complete move trajectory within color. Also report whether the eventual terminal position was already forced when that last decision started. These reported leads are not causal effects of an intervention."))
    prior=read(ROOT/"results/local-durable-defense-witnesses-2026-11-15-v1/audit.json")
    avoidable={e["folder"] for e in prior["losses"]}
    counts=Counter()
    seen=set()
    for cohort in COHORTS:
        p=read(ROOT/"results"/cohort/"protocol.json")
        for item in p["games"]:
            if item["stage"]!="population":continue
            side=item["color"]
            d=ROOT/p["output"]/item["id"]/"game"
            g=read(d/"replay.json")
            key=side,tuple(f["move"] for f in g["frames"][1:])
            if key in seen:continue
            seen.add(key)
            rows=list(map(json.loads,(d/"candidate.jsonl").read_text().splitlines()))
            for r, nxt in zip(rows,rows[1:]):
                assert nxt["ply"]==r["ply"]+2
                alarm=warning(r)
                target=(g["reason"]=="King capturable" and g["result"]==("0-1" if side=="white" else "1-0")
                        and nxt["ply"]==len(g["frames"])-2)
                counts["eligible"]+=1
                counts["warn"]+=alarm
                counts["nextKingLoss"]+=target
                counts["warnBeforeLoss"]+=alarm and target
                if target:
                    forced=str(d.relative_to(ROOT)) not in avoidable
                    counts["nextForced"]+=forced
                    counts["warnBeforeForced"]+=alarm and forced
    save(base/"audit.json",dict(counts=dict(counts)))
    print(dict(counts))


if __name__=="__main__":
    with compute_slot("audit one-own-turn lead of archived private warnings"):
        main()
