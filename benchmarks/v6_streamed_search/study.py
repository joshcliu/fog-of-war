"""Compare complete v6 turns before admitting a playing match."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock.study import save, sha
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_streamed_search.build import build

STRUCTURE = ("activeDigest","reserveDigest","rootDigest","positions","rootWorlds","freshWorlds","carriedWorlds","offPathWorlds")
POLICY = ("choice","strategy","iterations","expansions")


def packets(case):
    folder = ROOT / case["folder"]
    spec = json.loads((folder/"spec.json").read_bytes())
    with gzip.open(folder/"replay.json.gz","rt") as f:
        game = json.load(f)
    color = case["side"]
    offset = int(color=="black")
    board = referee.FowBoard()
    data = []
    frames = game["frames"]
    for ply, frame in enumerate(frames):
        if ply: board.push_uci(frame["move"])
        assert frame[color] == referee.observation(board, not offset)
        if ply % 2 != offset: continue
        seq=len(data)+1
        views=[r[color] for r in frames[max(0,ply-1):ply+1]]
        previous=frames[ply-1]["move"] if seq>1 else "-"
        data.append((previous,views,frame["clocks"][offset],{m.uci() for m in referee.fow_moves(board)}))
        if seq==case["turn"]: break
    assert len(data)==case["turn"]
    return spec[color+"Seed"], data


def peak_kib(pid):
    # Summing per-process lifetime high-water marks is a conservative upper bound.
    children = set()
    for path in Path(f"/proc/{pid}/task").glob("*/children"):
        children.update(int(s) for s in path.read_text().split())
    total=0
    for who in [pid,*children]:
        status=Path(f"/proc/{who}/status").read_text().splitlines()
        total+=int(next(s for s in status if s.startswith("VmHWM:")).split()[1])
    return total


def run_case(plan, index):
    out = ROOT/plan["output"]
    case = plan["cases"][index]
    folder = out/f"case-{index}"
    seed, data = packets(case)
    turn=case["turn"]
    order=[0,1,2]
    order=order[index%3:]+order[:index%3]
    # Reverse the whole ordering for the second measured repetition. Shadow trials
    # run afterward and always use the ordinary UCI process for the final values.
    roster=[(n,0) for n in order+order[::-1]]+[(1,1),(2,1)]
    trace=hashlib.sha256(json.dumps([(a,v,b) for a,v,b,_ in data]).encode()).hexdigest()
    save(folder/"input.json",dict(case=case,privateInputSHA256=trace,seed=seed,cpus=sorted(os.sched_getaffinity(0)),order=roster))
    for run,(n,shadow) in enumerate(roster):
        os.environ.update(FOW_STREAMED_SEARCH=str(n),FOW_STREAM_FIRST=str(turn),FOW_STREAM_LAST=str(turn),
                          FOW_STREAM_AUDIT="1",FOW_STREAM_SHADOW=str(shadow))
        args=SimpleNamespace(brain=out/"brain",engine=ROOT/plan["stockfish"],rounds=24,seed=seed)
        bot=Worker(args,"candidate",case["side"][0])
        try:
            for seq,(actual,views,bank,legal) in enumerate(data,1):
                end=time.monotonic()+180
                bot.send(wire(seq,actual,"-",bank,end,views))
                row=bot.read(end+2)
                if not row or row["choice"] not in legal or "strategy" not in row:
                    raise ValueError(f"unsearched/illegal decision at case {index} turn {seq}, {row}")
                assert row["streamWorkers"]==(n if seq==turn else 0)
            row.update(workers=n,shadow=bool(shadow),peakKiB=peak_kib(bot.proc.pid))
            save(folder/f"trial-{run}.json",row)
        finally:
            bot.close()


def grade(folder, cases):
    modes={1:[],2:[]}
    for i,case in enumerate(cases):
        rows=[json.loads((folder/f"case-{i}"/f"trial-{j}.json").read_text()) for j in range(8)]
        base=[r for r in rows if r["workers"]==0]
        ref=base[0]
        assert all(ref[f]==base[1][f] for f in STRUCTURE+POLICY)
        for n in modes:
            normal=[r for r in rows if r["workers"]==n and not r["shadow"]]
            shadow=next(r for r in rows if r["workers"]==n and r["shadow"])
            assert len(normal)==2
            work=normal+[shadow]
            modes[n].append(dict(
                kind=case["kind"],turn=case["turn"],seedFolder=case["folder"],side=case["side"],
                structure=all(r[f]==ref[f] for r in work for f in STRUCTURE),
                shadowPolicy=all(shadow[f]==ref[f] for f in POLICY),
                maxError=shadow["maxScoreError"],checks=shadow["scoreChecks"],
                moveAgrees=all(r["choice"]==ref["choice"] for r in normal),
                normalChoice=[r["choice"] for r in normal],originalChoice=ref["choice"],
                peakMiB=max(r["peakKiB"] for r in work)/1024,
                consumed=[r["preparedBoardsUsed"] for r in normal],
                duringEnumeration=[r["enumerationHits"] for r in normal],
                beforeFilterClosed=[r["readyAtCloseHits"] for r in normal],
                scored=[r["finishedBoards"] for r in normal],
                serialSeconds=[r["measuredSeconds"] for r in base],
                candidateSeconds=[r["measuredSeconds"] for r in normal],
                saving=1-median(r["measuredSeconds"] for r in normal)/median(r["measuredSeconds"] for r in base)))
    reports={}
    for n,rows in modes.items():
        slow=[r for r in rows if r["kind"]=="slow"]
        ordinary=[r for r in rows if r["kind"]=="ordinary"]
        criteria=dict(
            endpointsAndRoots=all(r["structure"] for r in rows),
            shadowParity=all(r["shadowPolicy"] for r in rows),
            scores=sum(r["checks"] for r in rows)>0 and max(r["maxError"] for r in rows)<=.05,
            moves=sum(r["moveAgrees"] for r in rows)>=7,
            memory=all(r["peakMiB"]<4096 for r in rows),
            slowReuse=sum(min(r["beforeFilterClosed"])>0 for r in slow)>=2,
            completeTime=median(r["saving"] for r in rows)>=.05,
            slowTime=median(r["saving"] for r in slow)>0,
            ordinaryTime=median(r["saving"] for r in ordinary)>=-.05)
        reports[n]=dict(rows=rows,criteria=criteria,qualifies=all(criteria.values()),
                        medianSaving=median(r["saving"] for r in rows))
    eligible=[n for n,r in reports.items() if r["qualifies"]]
    return dict(arms=reports,selected=max(eligible,key=lambda n:(reports[n]["medianSaving"],-n),default=None))


def main(protocol, plan):
    if state()!=1: raise RuntimeError("THP launcher required")
    for path,digest in (plan["hashes"]|plan["remoteHashes"]).items():
        if sha(ROOT/path)!=digest: raise ValueError(f"pin mismatch: {path}")
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(protocol,out/"protocol.json")
    binary=build(ROOT/plan["base"],out)
    save(out/"build.json",dict(sha256=sha(binary),sources={p.name:sha(p) for p in (out/"sources").iterdir() if p.is_file()}))
    save(out/"disabled-parity.json",check_parity(binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"]))
    allocation=hardware(plan["resources"],len(plan["cases"]))
    save(out/"allocation.json",allocation)
    lanes=allocation["lanes"]
    def work(i,lane):
        dest=out/f"case-{i}"
        dest.mkdir()
        with (dest/"worker.log").open("x") as log:
            cmd=["taskset","-c",",".join(map(str,lane)),sys.executable,"-Bu",__file__,protocol,str(i)]
            result=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT)
        if result.returncode: raise RuntimeError(f"case {i} exited {result.returncode}")
    for start in range(0,len(plan["cases"]),len(lanes)):
        with ThreadPoolExecutor(len(lanes)) as pool:
            jobs=[pool.submit(work,i,lanes[i%len(lanes)]) for i in range(start,min(start+len(lanes),len(plan["cases"])))]
            for job in jobs: job.result()
    result=grade(out,plan["cases"])
    save(out/"gate.json",result)
    if result["selected"]:
        from benchmarks.v6_streamed_search.matches import run_matches
        run_matches(plan,protocol,result["selected"])


if __name__=="__main__":
    protocol=Path(sys.argv[1]).resolve()
    plan=json.loads(protocol.read_bytes())
    if len(sys.argv)>2:
        run_case(plan,int(sys.argv[2]))
    else:
        with compute_slot(plan["id"]): main(protocol,plan)
