"""Pin a passing local candidate and audit every live grant before a Linux comparison."""
from hashlib import sha256
import json
from pathlib import Path

from benchmarks.greek_gift_model.prepare_defense import ROOT, compute_slot, hash_file, read, save
from benchmarks.v7_opening_clocks.field_replication import baseline_text
from benchmarks.v7_opening_clocks.opening_credit_field import read_allocations, roster, summarize

DESIGN = Path(__file__).with_name("opening_credit_field_protocol.json")


def immutable(path, value):
    if path.exists():
        assert read(path) == value, path
    else:
        save(path,value)


def main():
    p = read(DESIGN)
    local = ROOT/p["localPilot"]
    result = read(local/"result.json")
    if not result["qualified"]:
        print("Local gate closed; no Linux registration.")
        return
    assert len(result["scores"])==12 and not result["errors"]
    qualification = []
    for r in result["scores"]:
        assert read(local/"games"/r["id"]/"audited.json") == r and r["forfeit"] is None
        trace = local/"games"/r["id"]/(r["side"]+".jsonl")
        rows = [json.loads(line) for line in trace.read_text().splitlines()]
        a = read_allocations(rows[:r["finalAcceptedMoves"]],r["arm"])
        assert a["grants"]==r["grants"] and a["deferred"]==r["deferred"]
        qualification.append(dict(id=r["id"],log=hash_file(trace),**a))
    assert len({r["id"] for r in qualification})==12 and any(r["deferred"] for r in qualification)
    base = read(ROOT/"benchmarks/plans/sketch5-v7-reserve-independent-2026-11-22-v1.json")
    for key in ("frozenExperiment","modelPython","reserveBrain","stockfish","mistyArchive","resources","remoteHashes"):
        p[key]=base[key]
    # The earlier job pinned these two reserve artifacts solely to reuse its own binary.
    p["remoteHashes"]={k:v for k,v in p["remoteHashes"].items() if "/sketch5-v7-fitted-clock-reserve" not in k}
    p["output"]="results/"+p["id"]
    p["release"]=read(local/"build.json")["archive"]
    names=[ROOT/n for n in base["hashes"] if n.startswith(("benchmarks/greek_gift_model/","benchmarks/v5_deadline_reserve/","scripts/"))]
    names += [DESIGN,Path(__file__),DESIGN.with_name("opening_credit_field.py"),DESIGN.with_name("patient_reserve.py"),
              DESIGN.with_name("bank_playing.py"),DESIGN.with_name("isolated_bank_study.py"),DESIGN.with_name("bank_reserve.py"),
              DESIGN.with_name("phase_profile.py"),DESIGN.with_name("build_bank.py"),DESIGN.with_name("field_replication.py"),
              DESIGN.with_name("recount_bank.py"),ROOT/"vendor/mit-starter/baseline.py"]
    art = ROOT/"results"/("local-"+p["id"].removeprefix("sketch5-")+"-registration")
    art.mkdir(exist_ok=True)
    immutable(art/"pilot-audit.json",qualification)
    starter = art/"capture-baseline.py"
    instrumented = baseline_text()
    starter_contract=ROOT/"results/local-v7-clock-field-contracts-2026-11-22-v1.json"
    assert sha256(instrumented.encode()).hexdigest() == read(starter_contract)["instrumentedStarter"]
    if starter.exists():
        assert starter.read_text()==instrumented
    else:
        starter.write_text(instrumented)
    p["instrumentedStarter"] = str(starter.relative_to(ROOT))
    names.extend([local/"result.json",local/"build.json",local/"parity.json",local/"player.py",starter,
                  art/"pilot-audit.json",starter_contract])
    names.extend(local/"sources"/n for n in ("brain.cpp","search.hpp","opening_credit.hpp"))
    p["hashes"]={str(k.resolve().relative_to(ROOT)):hash_file(k) for k in names}
    for name in set(p["hashes"]) & set(p["remoteHashes"]):
        assert p["hashes"][name]==p["remoteHashes"][name]
    # Verify complete matching, distinct seeds by opponent and stage, and the score gate on fixtures.
    sets = []
    for stage,n in (("safety",18),("match",432)):
        specs = roster(p,stage)
        assert len(specs)==n==len({s["id"] for s in specs})
        sets.append({(s["whiteSeed"],s["blackSeed"]) for s in specs})
        fixture=[dict(s,points=float(s["arm"]=="pressure"),grants=[] if s["arm"]=="ordinary" else [5],
                      deferred=[7] if s["arm"]=="pressure" else [],measuredSearchSeconds=1.,
                      chargedSeconds=2.,sources={"search":1},forfeit=None) for s in specs]
        assert summarize(p,fixture,stage)["advance"]
        for row in fixture:
            row["forfeit"]="white"
        assert not summarize(p,fixture,stage)["advance"]
    assert sets[0].isdisjoint(sets[1])
    dest=ROOT/"benchmarks/plans"/(p["id"]+".json")
    immutable(dest,p)
    print(dest)
    print(f"Verified {len(qualification)} real games and {sum(len(r['grants']) for r in qualification)} grants.")


if __name__=="__main__":
    with compute_slot("Qualify opening-credit source and matched field protocol"):
        main()
