"""Cross the past and current survival filters on an identical private decision."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_search_allocation.boundary_probe import digest, replay
from benchmarks.v6_misty_transfers.private_ablation import placement


def build(plan, out):
    source = out/"sources"
    shutil.copytree(ROOT/plan["source"], source)
    belief = source/"belief.cpp"
    belief.write_text(replace(belief.read_text(), "const bool relax_enabled=", "bool relax_enabled="))
    brain = source/"brain.cpp"
    s = replace(brain.read_text(), "bool empty=false;", """
        const bool past = relax_enabled, current_filter = transfer_flag("FOW_AUDIT_CURRENT_RELAXED");
        const size_t audit_limit = """+str(plan["maxColdBoards"])+""";
        std::vector<std::string> private_tokens;
        bool empty=false;""")
    s = replace(s, 'timespec stamp{};', '''relax_enabled = forced=="-" ? current_filter : past;
            if(actual!="-") private_tokens.push_back("a:"+actual);
            timespec stamp{};''')
    s = replace(s, "views.push_back(view);", 'private_tokens.push_back("o:"+view);views.push_back(view);')
    s = replace(s, 'm.set("seq",seq);', (ROOT/"benchmarks/v6_misty_transfers/filter_paths.inc").read_text()
                +'\n            if(prefix) private_tokens.push_back("a:"+forced);\n            m.set("seq",seq);')
    brain.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(brain),"-o",str(out/"brain")],check=True)
    for mode in ("00","01","10","11"):
        wrapper = out/(mode+".sh")
        wrapper.write_text("#!/bin/sh\nexport FOGITOS_V6_FRONTIER=0 FOGITOS_V6_IDLE=0 "
                           f"FOGITOS_V6_RELAX_SURVIVAL={mode[0]} FOW_AUDIT_CURRENT_RELAXED={mode[1]}\nexec "
                           +shlex.quote(str(out/"brain"))+' "$@"\n')
        wrapper.chmod(0o700)


def run_case(case, plan, out):
    path = ROOT/case["replay"]
    with gzip.open(path, "rt") as f:
        game = json.load(f)
    side = case["color"]
    seat = ("white","black").index(side)
    ply = 2*(plan["turn"]-1)+seat
    result = dict(case, ply=ply, eligible=False)
    frames = game["frames"]
    if len(frames) <= ply+1:
        return result
    wire = []
    for i, frame in enumerate(frames[:ply+1]):
        wire.append(frame[side])
        if i%2 == seat:
            wire.append(str(frame["clocks"][seat]))
    private = dict(privateWire=wire, ownMoves=[frames[i+1]["move"] for i in range(seat,ply,2)])
    modes, diagrams = {}, {}
    def evaluate(brain):
        args = SimpleNamespace(brain=brain,engine=ROOT/plan["engine"],seed=case["seed"],rounds=plan["rounds"])
        return replay(args, side[0], private)[-1]
    for mode in ("00","01","10","11"):
        row = evaluate(out/(mode+".sh"))
        assert row["relaxOn"] == (mode[1]=="1") and not row["idleOn"] and not row["frontierOn"]
        assert row["iterations"]==plan["rounds"]+plan["settlingPasses"] and not row["empty"]
        assert not row.get("coldCarried") and not row.get("canonicalCarried")
        if mode in ("00","11"):
            ref = evaluate(ROOT/plan["reference"]/("off.sh" if mode=="00" else "relaxed.sh"))
            for key in ("choice","positions","rootWorlds","expansions","strategy","iterations"):
                assert row[key]==ref[key], (case["id"],mode,key)
        modes[mode] = {k:row[k] for k in ("choice","strategy","carriedWorlds","positions","iterations",
                                            "terminalCheckBypasses","coldMove","coldStrategy","canonicalMove",
                                            "canonicalStrategy") if k in row}
        if "auditFens" in row:
            diagrams[mode] = frozenset(row["auditFens"])
    # Truth is available only after all four private decisions have been recorded.
    equal = {}
    for a in diagrams:
        for b in diagrams:
            if a>=b:continue
            equal[a+"-"+b]=diagrams[a]==diagrams[b]
            if equal[a+"-"+b]:
                assert modes[a]["canonicalStrategy"]==modes[b]["canonicalStrategy"], (case["id"],a,b)
    truth = frames[ply]["board"]
    return result | dict(eligible=True,modes=modes,equalSets=equal,
        truthPlacement={k:any(placement(f)==truth for f in boards) for k,boards in diagrams.items()},
        setHashes={k:hashlib.sha256(("\n".join(sorted(v))).encode()).hexdigest() for k,v in diagrams.items()},
        privateSha256=hashlib.sha256(json.dumps(private,sort_keys=True).encode()).hexdigest(),
        played=frames[ply+1]["move"],beforeBank=frames[ply]["clocks"][seat])


def summarize(rows):
    result = {}
    for panel in ("development","heldout"):
        subset = [r for r in rows if r["panel"]==panel]
        available = [r for r in subset if r["eligible"]]
        def changes(key,a,b):
            return [r["id"] for r in available if key in r["modes"][a] and key in r["modes"][b]
                    and r["modes"][a][key]!=r["modes"][b][key]]
        result[panel] = dict(assigned=len(subset),eligible=len(available),
            coldEligible=sum("canonicalMove" in r["modes"]["00"] and "canonicalMove" in r["modes"]["11"] for r in available),
            warmChanges=changes("choice","00","11"),currentOnlyChanges=changes("choice","00","01"),
            pastOnlyChanges=changes("choice","00","10"),currentOnlyWithRelaxedPast=changes("choice","10","11"),
            coldChanges=changes("coldMove","00","11"),canonicalChanges=changes("canonicalMove","00","11"),
            exportable=sum("00-11" in r["equalSets"] for r in available),
            identicalFinalSets=sum(r["equalSets"].get("00-11",False) for r in available))
    return result


def run(path):
    plan=json.loads(path.read_text())
    for file,pin in plan["pins"].items():
        assert digest(ROOT/file)==pin,file
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    try:
        build(plan,out)
        def one(case):
            row = run_case(case,plan,out)
            (out/(case["id"]+".json")).write_text(json.dumps(row,indent=2)+"\n")
            return row
        with ThreadPoolExecutor(max_workers=plan["workers"]) as pool:
            rows=list(pool.map(one,plan["cases"]))
        summary=summarize(rows)
        summary["binarySha256"]=digest(out/"brain")
        (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
        print(json.dumps(summary))
    except BaseException as exc:
        (out/"failure.json").write_text(json.dumps(dict(error=repr(exc)))+"\n")
        raise


if __name__=="__main__":
    with compute_slot("Fogitos v6 survival filter history crossover"):
        run(Path(sys.argv[1]).resolve())
