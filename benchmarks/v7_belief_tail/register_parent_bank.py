"""Enroll every first v7 recovery call in the two frozen fields, with recorded bank."""
from pathlib import Path
import gzip
import json
import random

from benchmarks.v7_belief_tail.engine_study import ROOT, HERE, PLAN, digest


def register():
    src = json.loads(PLAN.read_bytes())["frozen"]
    fields = json.loads((ROOT/"results/local-v7-belief-tail-2026-11-23-v1/census.json").read_bytes())["fields"]
    cases = []
    rng = random.Random(2026112319)
    for field in sorted(fields):
        for path in sorted((ROOT/"results"/field/"match").glob("*-ordinary-*/spec.json")):
            spec = json.loads(path.read_bytes())
            seat = spec["color"]
            tr = path.with_name(seat+".jsonl.gz")
            with gzip.open(tr,"rt") as f:
                rows = list(map(json.loads,f))
            row = next((r for r in rows if r.get("reserveAttempts",0)>0),None)
            if row is None: continue
            order=["current","allParents"]
            rng.shuffle(order)
            case = dict(folder=str(path.parent.relative_to(ROOT)),side=seat,turn=row["decision"],
                seed=spec[seat+"Seed"],bank=row["bank"],historicalRecovery=bool(row["reserveSuccesses"]),
                overflows=row["overflowUpdates"],order=order,specSha=digest(path),traceSha=digest(tr),
                replaySha=digest(path.with_name("replay.json.gz")))
            cases.append(case)
    assert len(cases)==12
    plan=dict(id="sketch5-v7-complete-parent-bank-2026-11-23-v1",cases=cases,frozen=src,
        frozenSha=digest(ROOT/src),sourceParts={name:digest((ROOT/src).with_name(name)) for name in ["reserve.hpp","deep.hpp"]},
        allocation="One pinned core per private history, arms sequential in locked order, maximum 6 GiB per process. One repetition. No influence on the separate speed experiment.",
        intervention="At every actual cap crossing retain *all* pre-crossing parents in the previously verified 24-byte private codec. Replace the previous bank. Start from the most recent parent boundary and include the crossing observation. Try the regular reserve first. Try the additional parent bank only with time left from the same recovery call. Deduct all earlier packing seconds from available bank, and charge current turn update before applying the normal 5s/10%/bank-2 limit. Private moves/views only, include up to two subsequent own decisions as a persistence test.",
        gate="Frozen must reproduce at least 10/12 archived recovered-or-empty labels and each first empty decision and overflow count. Require at least two additional positions with nonempty support two decisions later, zero losses of baseline persistent successes, extra index <=96 MiB, packing <=1s at each overflow. Only then propose strength forks. Report per-seat controls, even if the gate fails; no substitution for missing follow-up or retry on bad clock.")
    dest=HERE/"parent-bank-protocol.json"
    encoded=json.dumps(plan,indent=2)+"\n"
    if dest.exists() and dest.read_text()!=encoded:raise ValueError("Protocol locked")
    dest.write_text(encoded)
    print(len(cases),sum(c['historicalRecovery'] for c in cases))
if __name__=="__main__": register()
