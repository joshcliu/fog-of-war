"""Board-for-board private replay and tail-cost comparison on one pinned core per history."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import mean
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot

PLAN = HERE / "engine-protocol.json"
MODES = ("frozen", "compiled", "batch", "collector", "combined")


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def save(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected exactly one frozen anchor: {old}")
    return text.replace(old, new)


def make_source(plan):
    frozen = ROOT / plan["frozen"]
    if digest(frozen) != plan["frozenSha"]:
        raise ValueError("Frozen submitted source differs")
    original = frozen.read_text()
    moves = original[original.index("template<class Emit>"):original.index("State apply(")]
    tiled = replace_once(moves, "template<class Emit> void moves(const State& s,bool side,Emit emit)",
                        "template<class Menus,class Emit> void tileMoves(const State& s,bool side,Menus lookup,Emit emit)")
    tiled = replace_once(tiled, "slides(from,occupied,p!=3,p!=2)", "lookup(from)")
    begin, end = original.index("int fb_observe("), original.index("int fb_move(")
    scalar = original[begin:end].replace("int fb_observe(", "static int compiledObserve(")
    scalar = replace_once(scalar, "Evidence evidence(", "CompiledView evidence(")
    scalar = replace_once(scalar, "child.halfmove>=100 || (check&&!survived(child,mover)) || !evidence.matches(child)",
                          "!evidence.accepts(child,check,mover)")
    implementations = ((HERE.parent / "v7_compiled_view/compiled_view.hpp").read_text() + tiled +
                       (HERE / "engine.hpp").read_text() + scalar)
    return replace_once(original, 'extern "C" {', implementations + '\nextern "C" {')


def build(plan, out):
    (out / "belief.cpp").write_text(make_source(plan))
    probe = (HERE.parent / "v6_belief_parallel/probe.cpp").read_text()
    probe = replace_once(probe, "    if(argc!=4) return 2;", '''
    if(argc==2 && std::string(argv[1])=="contract"){engineContract();return runContract();}
    if(argc!=4) return 2;''')
    probe = replace_once(probe, 'const bool parallel=std::string(argv[1])=="two";', '''
    const std::string mode=argv[1];
    auto observe=fb_observe;
    if(mode=="batch")observe=engineObserve<true,false>;
    else if(mode=="collector")observe=engineObserve<false,true>;
    else if(mode=="combined")observe=engineObserve<true,true>;
    else if(mode=="compiled")observe=compiledObserve;
    else if(mode!="frozen")return 2;''')
    probe = replace_once(probe, "(parallel?parallel_observe:fb_observe)", "observe")
    driver = (HERE.parent / "v7_compiled_view/contract.cpp").read_text() + (HERE / "engine_contract.hpp").read_text() + probe
    (out / "driver.cpp").write_text('#include "belief.cpp"\n' + driver)
    binary = out / "belief-probe"
    subprocess.run(["c++", "-O3", "-std=c++17", "-Werror=return-type", str(out/"driver.cpp"), "-o", str(binary)], check=True)
    return binary


def transcript(case):
    folder = ROOT / case["folder"]
    path = folder / "replay.json.gz"
    if digest(path) != case["replaySha"] or digest(folder/"spec.json") != case["specSha"]:
        raise ValueError("Replay source changed")
    spec = json.loads((folder / "spec.json").read_bytes())
    if spec[case["side"] + "Seed"] != case["seed"]:
        raise ValueError("Decision seed changed")
    with gzip.open(path, "rt") as handle:
        frames = json.load(handle)["frames"]
    events = []
    for ply, f in enumerate(frames[:-1]):
        events.append(f[case["side"]])
        if ply % 2 == int(case["side"] == "black"):
            if ply//2+1 == case["turn"]:
                return "\n".join(events)+"\n"
            events.append("move "+frames[ply+1]["move"])
    raise ValueError("Truncated input")


def cpu_times():
    counts = {}
    for line in Path("/proc/stat").read_text().splitlines():
        tag, *ticks = line.split()
        if tag.startswith("cpu") and tag[3:].isdigit():
            ticks = list(map(int,ticks[:8]))
            counts[int(tag[3:])] = (sum(ticks), ticks[3]+ticks[4])
    return counts


def lanes(n):
    first = cpu_times()
    time.sleep(1)
    last = cpu_times()
    # Check the scheduler permits each selected CPU, even if the launcher's
    # initial affinity is narrower. All trial commands are pinned explicitly.
    inherited = os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0, set(first))
        allowed = os.sched_getaffinity(0)
    finally:
        os.sched_setaffinity(0, inherited)
    ranked = sorted(allowed, key=lambda i: (-(last[i][1]-first[i][1])/max(1,last[i][0]-first[i][0]), i))
    cores = {}
    for cpu in ranked:
        topo = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        core = (topo.joinpath("physical_package_id").read_text(), topo.joinpath("core_id").read_text())
        cores.setdefault(core,cpu)
    mem = int(next(l.split()[1] for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemAvailable:")))
    return list(cores.values())[:min(n,max(1,(mem//(1024**2)-12)//6))]


def one_case(out, idx, c, cpu):
    folder = out / str(idx)
    folder.mkdir()
    binary = out / "belief-probe"
    events = transcript(c)
    trials = []
    reference = None
    for j, mode in enumerate(c["order"]):
        run = subprocess.run(["taskset", "-c", str(cpu), "prlimit", "--as="+str(6*1024**3), "--",
                              binary,mode,c["side"],str(c["seed"])], input=events, text=True,
                             capture_output=True, timeout=1200)
        (folder / f"{j}-{mode}.txt").write_text(run.stdout)
        if run.returncode:
            raise RuntimeError(f"case {idx} {mode}: {run.returncode} {run.stderr[-400:]}")
        rows = [l.split() for l in run.stdout.splitlines()]
        if len(rows)!=len(events.splitlines()):
            raise ValueError("Missing operations")
        counters = [r[2:] for r in rows]
        if reference is None:
            reference = counters
        if counters != reference:
            first = next(i for i in range(len(rows)) if counters[i]!=reference[i])
            raise ValueError(f"Case {idx} op {first+1} ordered state discrepancy in {mode}")
        target = rows[-1]
        if [int(target[i]) for i in (5,7,9)] != [c["positions"], c["reserve"], c["overflows"]]:
            raise ValueError(f"Historical endpoint mismatch at {idx} ({mode}): {target[5:10]}")
        # The recorded live belief timer covers the post-own-move observation
        # and the next opponent observation. The prior own action has its own timer.
        if rows[-2][2:4]!=["0","0"] or target[2:4]!=["0","1"]:
            raise ValueError("Unexpected timing boundary")
        elapsed = [float(r[0]) for r in rows]
        trials.append(dict(mode=mode,target=sum(elapsed[-2:]),prefix=sum(elapsed),maxOp=max(elapsed),
                           rssMiB=max(int(r[1]) for r in rows)/1024))
        save(folder / "trials.json", trials)
        print(f"case={idx} trial={j+1} mode={mode} target={trials[-1]['target']:.3f}",flush=True)
    return dict(case=c,cpu=cpu,operations=len(reference),digest=sha256(events.encode()).hexdigest(),trials=trials)


def summarize(rows):
    def total(mode, groups, metric):
        return sum(mean(t[metric] for t in r["trials"] if t["mode"]==mode) for r in rows if r["case"]["group"] in groups)
    out = {}
    for mode in MODES:
        selected = [t for r in rows for t in r["trials"] if t["mode"]==mode]
        times = sorted(t["target"] for t in selected)
        out[mode] = dict(overflow=total(mode,["overflow"],"target"), belowCap=total(mode,["belowCap"],"target"),
                         ordinaryPrefix=total(mode,["ordinary"],"prefix"), allPrefix=total(mode,["ordinary","overflow","belowCap"],"prefix"),
                         maxRssMiB=max(t["rssMiB"] for t in selected),p99Target=times[-1],maxTarget=max(times),
                         secondsAbove10=sum(max(0,x-10) for x in times)/2,targetsOver10=sum(x>10 for x in times))
    frozen, combined = out["frozen"], out["combined"]
    ratio = (combined["overflow"]+combined["belowCap"])/(frozen["overflow"]+frozen["belowCap"])
    return dict(arms=out,tailRatio=ratio,ordinaryRatio=combined["ordinaryPrefix"]/frozen["ordinaryPrefix"],
                passTiming=ratio<=.5 and combined["ordinaryPrefix"]<=1.05*frozen["ordinaryPrefix"]
                and all(combined[k]<frozen[k] for k in ("overflow","belowCap")),
                operations=sum(r["operations"] for r in rows), trials=sum(len(r["trials"]) for r in rows))


def main():
    plan = json.loads(PLAN.read_bytes())
    with compute_slot(plan["id"]):
        pins = json.loads((HERE/"engine-pins.json").read_bytes())["hashes"]
        for name,expected in pins.items():
            if digest(ROOT/name)!=expected: raise ValueError("Hash mismatch: "+name)
        out = ROOT / "results" / plan["id"]
        out.mkdir(exist_ok=False)
        shutil.copy(PLAN,out/"protocol.json")
        shutil.copy(HERE/"engine-pins.json",out/"pins.json")
        binary = build(plan,out)
        contract = subprocess.run([binary,"contract"],capture_output=True,text=True,check=True)
        cpus = lanes(len(plan["cases"]))
        save(out/"build.json",dict(binarySha=digest(binary),generatedSource=digest(out/"belief.cpp"),contract=contract.stdout.strip(),
            compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
            platform=platform.platform(),lanes=cpus,load=os.getloadavg()))
        rows = []
        # Each lane owns its queue if fewer physical cores are available than cases.
        def lane(i,cpu):
            for idx in range(i,len(plan["cases"]),len(cpus)):
                result = one_case(out,idx,plan["cases"][idx],cpu)
                save(out/str(idx)/"result.json",result)
        with ThreadPoolExecutor(max_workers=len(cpus)) as workers:
            jobs=[workers.submit(lane,i,cpu) for i,cpu in enumerate(cpus)]
            for job in as_completed(jobs): job.result()
        rows=[json.loads((out/str(i)/"result.json").read_bytes()) for i in range(len(plan["cases"]))]
        report=summarize(rows)
        save(out/"result.json",report)
        print(json.dumps(report),flush=True)


if __name__=="__main__":
    main()
