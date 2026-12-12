"""Read two sealed archived games and compare independent, fixed-work private replays."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT = Path("/mnt/md0/jcliu/fow-arena-route")
RUN = ROOT / "runs/rc18-quiet-frontier-20261202-v1"
DATA = ROOT / "runs/rc12c-white-belief-confirmation-20261201-v1/field"
HERE = Path(__file__).resolve().parent
ARMS = {"stock": ROOT / "release/v11-rc12c", "candidate": RUN / "v11-rc18"}
CASES = ((333, "white", 42), (351, "black", 31))
ROUNDS = 256
SEED = 328371409
FIELDS = ("decision", "choice", "positions", "rootWorlds", "iterations", "expansions", "bank",
          "kingOverride", "strategy", "growthStopped", "stoppedEarly", "beliefTrims", "beliefRepairs",
          "approximateBelief", "kingValueSearched", "kingRiskSample", "quietFrontierPublished")

def write_file(path, value):
    with path.open("x") as out:
        json.dump(value, out, indent=2)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def case_data(pair, color, turn):
    row, = [r for r in map(json.loads,(DATA/"verified.jsonl").read_text().splitlines())
            if (r["pair"], r["arm"], r["color"]) == (pair, "stock", color)]
    name = f"stock-{pair:03}-{color}"
    raw = (DATA/"v10-rc19/games"/(name+".json.gz")).read_bytes()
    assert sha(raw) == row["replaySHA256"] and row["failedSide"] is None
    game = json.loads(gzip.decompress(raw))
    assert not game["protocol"]["truncated"]
    records, views = [], []
    for event in game["protocol"]["events"]:
        if event["side"] != color:
            continue
        text = event["text"]
        if event["direction"] == "input":
            if len(text) == 64:
                views.append(text)
            elif text[:1].isdigit():
                assert 1 <= len(views) <= 2
                records.append(dict(views=views, bank=float(text)))
                views = []
        elif text.startswith("move "):
            records[-1]["actual"] = text.split()[1]
            if len(records) == turn:
                break
    assert len(records) == turn and len(records[-1]["actual"]) in (4,5)
    ply = 2*turn - int(color=="white")
    assert game["frames"][ply]["move"] == records[-1]["actual"]
    metrics = list(map(json.loads,(DATA/"v10-rc19/metrics"/(name+".candidate.jsonl")).read_text().splitlines()))
    m, = [item for item in metrics if item["decision"]==turn]
    assert m["move"]==records[-1]["actual"] and m["decisionSource"]=="search"
    observation = dict(private=records, color=color, seed=SEED, rounds=ROUNDS)
    grading = dict(replaySHA256=sha(raw), reply=game["frames"][ply+1]["move"],
                   actual={k:m[k] for k in FIELDS if k in m}, originalSource=m["decisionSource"])
    return observation, grading

def compile_copy(arm, cpus):
    package = ARMS[arm]
    src = HERE / (arm+"-native")
    shutil.copytree(package/"native",src)
    header = src/"search.hpp"
    original = header.read_text()
    target = "        root_board_values.assign(actual->actions.size(),Vec());"
    assert original.count(target)==1
    header.write_text(original.replace(target, (HERE/"tree_trace.inc").read_text()+target))
    binary = HERE/(arm+"-brain")
    command=["taskset","-c",cpus,"prlimit","--as=8589934592","--","c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",binary]
    subprocess.run(command,check=True)
    return {"sourceSHA256":sha(original.encode()),"instrumentedSHA256":sha(header.read_bytes()),"binarySHA256":sha(binary.read_bytes())}

def worker(arm, case, outdir):
    package = ARMS[arm]
    os.chdir(package)
    sys.path.insert(0,str(package))
    import player
    os.environ.update(runpy.run_path(str(package/"launch.py"))["DEFAULTS"])
    marker, tsv = outdir/"marker", outdir/"roots.tsv"
    for key in ("FOW_POLICY_FILE","FOW_BOOK_FILE"):
        asset=(package/os.environ[key]).resolve(strict=True)
        os.environ[key]=str(asset)
    os.environ.update(FOW_POSTMORTEM_MARKER=str(marker), FOW_POSTMORTEM_TSV=str(tsv),
        FOW_STREAMED_SEARCH="0", FOW_TACTICAL32="tactical", FOW_PRIOR_PYTHON=sys.executable,
        FOW_BELIEF_THREADS="1",FOW_PRIOR_SCRIPT=str(package/"benchmarks/v6_tactical_sampler/server.py"),
        FOW_PRIOR_MODEL=str(package/"model"), FOW_ENGINE_SECONDS="30", OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    engine=player.Worker(SimpleNamespace(brain=str(HERE/(arm+"-brain")),engine=str(package/"bin/stockfish14"),
                         seed=case["seed"],rounds=case["rounds"]), "candidate",case["color"][0])
    history, previous = [], "-"
    try:
        for i,row in enumerate(case["private"],1):
            if i == len(case["private"]):
                with marker.open("x") as out: out.write(row["actual"]+"\n")
            deadline=time.monotonic()+145
            engine.send(player.wire(i,previous,"-",row["bank"],deadline,row["views"]))
            answer=engine.read(deadline)
            if not answer or answer.get("choice","-") == "-":
                raise ValueError((arm,i,"missing native decision"))
            history.append({k:answer[k] for k in FIELDS if k in answer})
            previous=row["actual"]
    finally:
        engine.close()
    write_file(outdir/"decisions.json",history)

def grade(outdir, reply):
    roots, lines, own = {}, {}, set()
    for text in (outdir/"roots.tsv").read_text().splitlines():
        kind, idx, *v = text.split("\t")
        if kind=="root":
            assert idx not in roots
            roots[idx]=(float(v[0]),float(v[1]),v[2])
        elif kind=="own":
            assert idx in roots and idx not in own
            own.add(idx)
        elif v[0]==reply:
            assert idx not in lines and idx in own
            lines[idx]=dict(hidden=int(v[1]),edge=int(v[2]),answers=int(v[3]),policy=float(v[4]),
                            terminal=int(v[5]),recaptures=v[6:])
    assert own==set(roots) and roots
    events={"represented":list(lines),"hidden":[i for i,v in lines.items() if v["hidden"]],
        "edge":[i for i,v in lines.items() if v["edge"]],"responseExpanded":[i for i,v in lines.items() if v["answers"]],
        "couldRecapture":[i for i,v in lines.items() if v["recaptures"]],
        "recaptureExpanded":[i for i,v in lines.items() if v["recaptures"] and v["answers"]],
        "positiveReplyPolicy":[i for i,v in lines.items() if v["policy"]>0]}
    def summarize(indices):
        return dict(roots=len(indices),uniqueFens=len({roots[i][2] for i in indices}),
                    **{label:sum(roots[i][pos] for i in indices)/sum(v[pos] for v in roots.values())
                       for pos,label in enumerate(("priorMass","reachMass"))})
    return {"total":summarize(roots), **{k:summarize(v) for k,v in events.items()},
            "allTargetReplyShares":[lines[i]["policy"] for i in lines]}

def run():
    sys.path.insert(0,str(ROOT/"runs/rc13-clock-validation-20261130-v1/capacity"))
    from capacity import available, trial
    assert not any(k.startswith("FOW_") for k in os.environ)
    qualified=json.loads((RUN/"qualified.json").read_text())
    for arm,key in [("stock","parent"),("candidate","sha256")]:
        trial.verify(ARMS[arm],qualified[key])
    cases = [case_data(*case) for case in CASES]
    # Immutable receipt, then assign at most two free lane locks. Never displace a timed game.
    leases=[]
    while not leases:
        leases=available(2,[])
        if not leases: time.sleep(15)
    groups=[",".join(map(str,lane)) for lane,_ in leases]
    write_file(HERE/"receipt.json",dict(sourceSHA256=sha(Path(__file__).read_bytes()),traceSHA256=sha((HERE/"tree_trace.inc").read_bytes()),
             packages=qualified,lanes=groups,rounds=ROUNDS,seed=SEED,cases=CASES))
    try:
        with ThreadPoolExecutor(max_workers=len(groups)) as pool:
            builds=dict(zip(ARMS,pool.map(lambda args:compile_copy(*args),[(arm,groups[i%len(groups)]) for i,arm in enumerate(ARMS)])))
        write_file(HERE/"builds.json",builds)
        def examine(index):
            outputs=[]
            for j in range(index,len(cases),len(groups)):
                case, grading=cases[j]
                pair=CASES[j][0]
                arm_results={}
                for arm in (("stock","candidate") if j==0 else ("candidate","stock")):
                    outdir=HERE/f"{pair}-{arm}";outdir.mkdir()
                    subprocess.run(["taskset","-c",groups[index],"prlimit","--as=8589934592","--","timeout","--kill-after=10s","18m",
                                   str(trial.PY),"-B",__file__,"worker",arm,str(outdir)],input=json.dumps(case).encode(),check=True)
                    history=json.loads((outdir/"decisions.json").read_text())
                    arm_results[arm]={"turns":history,"coverage":grade(outdir,grading["reply"])}
                for a,b in zip(arm_results["stock"]["turns"],arm_results["candidate"]["turns"]):
                    assert a["positions"]==b["positions"] and a.get("iterations")==b.get("iterations")
                output=dict(pair=pair,privateSHA256=sha(json.dumps(case).encode()),grading=grading,arms=arm_results)
                write_file(HERE/f"pair-{pair}.json",output)
                outputs.append(output)
            return outputs
        with ThreadPoolExecutor(max_workers=len(groups)) as pool:
            all_outputs = [case for rows in pool.map(examine,range(len(groups))) for case in rows]
        write_file(HERE/"final.json",all_outputs)
    finally:
        for _,handles in leases:
            for handle in handles: handle.close()

if __name__=="__main__":
    if sys.argv[1:]:
        worker(sys.argv[2],json.load(sys.stdin),Path(sys.argv[3]))
    else:
        run()
