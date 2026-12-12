"""Compare private-sighting response search with frozen-behavior v7 in matched games."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_behavioral_prior import field as paired
from benchmarks.v7_information_cost import sighting_build

infra, bank, jobs = paired.infrastructure, paired.bank, paired.jobs
read, save, digest = paired.read, paired.save, paired.digest
HERE = Path(__file__).resolve().parent


def launch(p, spec, focal, seed, log):
    if not focal:
        return infra.launch(p, spec, False, seed, log)
    argv = jobs.actor(p, log, seed, ROOT/p["output"]/"brain")
    argv.insert(1, "FOGITOS_SIGHTING=" + ("1" if spec["arm"]=="weighted" else "0"))
    return argv


def play(p, dest):
    spec = read(dest/"spec.json")
    original_match = bank.matches.referee.run_match
    ordinary_audit = bank.audit_game

    def match(*args, **kwargs):
        game = original_match(*args, **kwargs)
        if spec["opponent"] == "auxiliary":
            other = "black" if spec["color"]=="white" else "white"
            log = dest/(other+".jsonl")
            if log.exists():
                raw = log.read_bytes()
                with gzip.open(dest/(other+"-raw.jsonl.gz"), "xb") as archive:
                    archive.write(raw)
                with log.open("w") as output:
                    for line in raw.splitlines():
                        row = json.loads(line)
                        assert type(row["fallback"]) is bool and "bank" not in row
                        row.update(bank=row["clockAtPrompt"], decisionSource="fallback" if row["fallback"] else "search")
                        print(json.dumps(row),file=output)
        return game

    def audit(plan, folder, s, table):
        row = ordinary_audit(plan, folder, s, table)
        color = s["color"]
        path = folder/(color+".jsonl.gz")
        with gzip.open(folder/"replay.json.gz","rt") as f:
            frames = json.load(f)["frames"]
        seat = int(color=="black")
        accepted = len(frames[seat+1::2])
        turns = (bank.traces(path) if path.exists() else [])[:accepted]
        active = [t for t in turns if "sightingBindings" in t]
        assert s["arm"]=="weighted" or not active
        with gzip.open(folder/"isolation.json.gz","rt") as f:
            events = json.load(f)
        assert not any(e.get("unresolvedStop") for e in events)
        extensions = [e for e in events if "extensionSeconds" in e]
        assert len(extensions)==sum("controlError" in e for e in events)
        assert all(all(z["state"] in ("T","t","Z") for z in e["processes"]) for e in extensions)
        totals = {k:sum(t.get(k,0) for t in turns) for k in
                  ("iterations","expansions","sightingBindings","sightingReplies","sightingAnswers","beliefSeconds")}
        return dict(row, **totals, accepted=accepted, missingTrace=accepted-len(turns),
                    applied=sum(t["sightingBindings"]>0 for t in active), endBank=frames[-1]["clocks"][seat])

    with patch.object(bank.matches.referee,"run_match",match), patch.object(bank,"launch_argv",launch), \
         patch.object(infra.isolation,"PreserveStops",infra.PatientStops), patch.object(bank,"audit_game",audit):
        bank.play(p,dest,{})


def run(p, path):
    assert bank.state() == 1
    for f,h in (p["hashes"]|p["remoteHashes"]).items():
        assert digest(ROOT/f)==h, f
    out = ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    local = read(ROOT/p["qualification"]/"result.json")
    assert local["defaultParity"] and local["contract"]
    sighting_build.build(ROOT/p["frozenExperiment"]/"sources",out)
    pins = read(ROOT/p["qualification"]/"build.json")["sources"]
    assert all(digest(out/"sources"/f)==h for f,h in pins.items())
    subprocess.run(["c++","-std=c++17","-pthread","-O3","-I",out/"sources",HERE/"sighting_contract.cpp","-o",out/"contract"],check=True)
    subprocess.run([out/"contract"],check=True)
    adapter_dir = ROOT/".build"/p["id"]
    bank.unpack(ROOT/p["mistyArchive"],adapter_dir,p["remoteHashes"][p["mistyArchive"]])
    shim = adapter_dir/"benchmarks/misty_deadline_contract/adapter.py"
    source = bank.replace(shim.read_text(),"        self.own=chosen\n",
                          '        row["decisionSource"]=row["source"]\n        self.own=chosen\n')
    compile(source,str(shim),"exec")
    shim.write_text(source)
    binary = digest(out/"brain")
    save(out/"build.json",dict(brain=binary, sources=pins, adapter=digest(shim), contract=digest(out/"contract")))
    alloc = bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes = bank.shared.bounded.LANES = alloc["lanes"]
    save(out/"allocation.json",alloc)
    def check(i):
        dest=out/"isolation"/str(i)
        dest.mkdir(parents=True)
        receipt=bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"--lane",dest],dest/"worker",i,timeout=90)
        return receipt["returncode"]==0
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        checks=list(pool.map(check,range(len(lanes))))
    save(out/"isolation"/"result.json",dict(checks=checks))
    assert all(checks)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    for side in ("white","black"):
        d=out/"parity"/side
        d.mkdir(parents=True)
        save(d/"result.json",jobs.probe(p,d,dict(stage="parity",white=side=="white",seed=p["probeSeed"])))
    for stage in ("safety","match"):
        with patch.object(jobs,"__file__",__file__):
            rows=jobs.execute(p,path,stage,infra.roster(p,stage),lanes)
        result=paired.score(p,rows,stage)
        assert digest(out/"brain")==binary
        save(out/(stage+"-summary.json"),result)
        if not result["advance"] or stage=="match":
            save(out/"result.json",dict(stage=stage,summary=result))
            break


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    p=read(path)
    if len(sys.argv)==2:
        with bank.compute_slot(p["id"]):
            run(p,path)
    elif sys.argv[2]=="--lane":
        with patch.object(infra.isolated_bank_study,"ObservedStops",infra.PatientStops):
            infra.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        play(p,Path(sys.argv[2]))
