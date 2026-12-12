"""Seal planning choices on private boards, then test the plans on recorded positions."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean, median
from time import monotonic
import hashlib
import json
import multiprocessing
import os
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.scouting_value.policy import Oracle, compare, evaluate, reply_seeds
from benchmarks.scouting_value.verify import qualify
from benchmarks.reply_frequency.study import digest

PLAN = Path("benchmarks/plans/local-scouting-value-2026-11-15-v1.json")
LIBRARY = None


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    with path.open("x") as f:
        json.dump(value, f, indent=2)
        f.write("\n")


def checksum(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def initialize(path):
    global LIBRARY
    LIBRARY = Oracle(path.resolve())


def private_case(case):
    folder = Path(case["folder"])
    frames = read(folder/"replay.json")["frames"][:case["ply"]+1]
    log = [r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()) if r["ply"] <= case["ply"]]
    row = log[-1]
    side = case["side"]
    assert digest([side, *(f[side] for f in frames), *(r["move"] for r in log[:-1])]) == case["history"]
    assert row["move"] == case["actions"][0] and row["ply"] == case["ply"]
    started = monotonic()
    roots = sorted(row["roots"], key=lambda fen: digest(["scout-split-v1", case["history"], fen]))
    view = frames[-1][side]
    boards = [FowBoard(fen) for fen in roots]
    menu = set(row["kingGuard"]["counts"])
    assert len({position_key(b) for b in boards}) == len(roots) and len(roots) >= 4
    assert all(b.turn == (side == "white") and observation(b, b.turn) == view and
               {m.uci() for m in fow_moves(b)} == menu for b in boards)
    seeds = list(reply_seeds(case["history"], "training", 2))
    arms = [[[LIBRARY.branch(fen, action, seed, capture) for seed,capture in seeds]
             for fen in roots] for action in case["actions"]]
    decision = compare(arms)
    return dict(case, roots=len(roots), decision=decision, seconds=monotonic()-started)


def evaluation_case(row):
    decision = row["decision"]
    if decision is None:
        return None
    folder = Path(row["folder"])
    board = FowBoard()
    for f in read(folder/"replay.json")["frames"][1:row["ply"]+1]:
        board.push_uci(f["move"])
    fen = board.fen(en_passant="fen", promoted=True)
    private = next(r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()) if r["ply"]==row["ply"])
    in_roots = any(position_key(board) == position_key(FowBoard(x)) for x in private["roots"])
    seeds = list(reply_seeds(row["history"], "independent-factual-test", 8))
    arms = []
    for plan, action in zip(decision["plans"], row["actions"], strict=True):
        branches = [LIBRARY.branch(fen, action, seed, capture) for seed,capture in seeds]
        arms.append(dict(overall=evaluate(plan,[branches]), uniform=evaluate(plan,[branches[:8]]),
                         captures=evaluate(plan,[branches[8:]]), immediateView=branches[0].view))
    return dict(history=row["history"], side=row["side"], seed=row["seed"], source=row["source"], group=row["group"],
                ply=row["ply"], actions=row["actions"], inRoots=in_roots, switch=decision["switch"], arms=arms)


def summarize(rows):
    switched = [r for r in rows if r["switch"]]
    out = dict(pairs=len(rows), switches=len(switched), switchedSeeds=len({r["seed"] for r in switched}),
               distinctSeeds=len({r["seed"] for r in rows}), truthInRoots=sum(r["inRoots"] for r in rows))
    for mode in ("overall", "uniform", "captures"):
        deltas = defaultdict(lambda: defaultdict(list))
        for r in rows:
            base, alt = [a[mode] for a in r["arms"]]
            chosen = alt if r["switch"] else base
            vals = dict(overNative=chosen["informed"]-base["informed"], overEntropy=chosen["informed"]-alt["informed"],
                        nativeInformation=base["informed"]-base["blind"], entropyInformation=alt["informed"]-alt["blind"])
            for k,v in vals.items():
                deltas[k][r["seed"]].append(v)
        out[mode] = {}
        for k,v in deltas.items():
            data=[mean(v[s]) for s in sorted(v)]
            rng=random.Random(1265444)
            draws=sorted(mean(rng.choices(data,k=len(data))) for _ in range(5000))
            out[mode][k] = dict(mean=mean(data),interval=[draws[124],draws[4874]])
    return out


def main():
    plan=read(PLAN)
    for path,h in plan["pins"].items():
        assert checksum(path)==h,path
    out=Path(plan["output"])
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",plan)
    lib=out/"scout.so"
    subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC","benchmarks/scouting_value/branch.cpp","-o",str(lib)],check=True)
    initialize(lib)
    audit=qualify(LIBRARY)
    save(out/"qualification.json",dict(audit,sha256=checksum(lib)))
    cases=[]
    known=set()
    for group, paths in plan["groups"].items():
        for x in read(paths["choices"]):
            if x["history"] in known:
                continue
            known.add(x["history"])
            cases.append(dict(x,group=group,folder=str(Path(paths["source"])/x["source"]/"game")))
    with ProcessPoolExecutor(3,mp_context=multiprocessing.get_context("spawn"),initializer=initialize,initargs=(lib,)) as pool:
        private=list(pool.map(private_case,cases))
        save(out/"private.json",private)
        committed=checksum(out/"private.json")
        factual=[r for r in pool.map(evaluation_case,read(out/"private.json")) if r is not None]
    assert checksum(out/"private.json")==committed
    save(out/"factual.json",factual)
    groups={k:summarize([r for r in factual if r["group"]==k]) for k in plan["groups"]}
    for k,v in groups.items():
        times=sorted(r["seconds"] for r in private if r["group"]==k)
        v.update(inputPairs=len(times),medianSec=median(times),p99Sec=times[int(.99*(len(times)-1))])
    terminal_folder=Path(plan["terminal"])
    terminal=read(terminal_folder/"protocol.json")
    rows=read(terminal_folder/"rows.json")
    assert len(rows)==read(terminal_folder/"independent-review.json")["branches"]==128
    choices={r["source"]:r for r in private if r["group"]=="development"}
    keys=set()
    points=defaultdict(lambda: [0.,0.,0.])
    changes=set()
    for r in rows:
        j=r["job"]; c=terminal["cases"][str(j["parent"])]
        assert j==terminal["jobs"][j["index"]] and r["status"]=="complete"
        choice=choices[c["originGame"]]
        assert c["ply"]==choice["ply"] and c["actions"]==choice["actions"]
        arm=int(bool(choice["decision"] and choice["decision"]["switch"]))
        if arm: changes.add(c["originSeed"])
        assert j["index"] not in keys
        keys.add(j["index"])
        score={"1/2-1/2":.5,"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black")}[r["result"]]
        total=points[f"{'sibling' if c['sibling'] else 'factual'}-{j['opponent']}"]
        total[j["action"]] += score
        if j["action"]==arm:total[2]+=score
    passed = all(g["switchedSeeds"]>=8 and all(g["overall"][k]["interval"][0]>0 for k in ("overNative","overEntropy"))
                 for g in groups.values()) and all(p[2]>=max(p[:2]) for p in points.values())
    summary=dict(groups=groups, terminalControlOrder=["native","alwaysEntropy","scout"], terminalOutOf=16,
                 terminal=points,terminalSwitchedSeeds=len(changes),passed=passed,privateSha256=committed)
    save(out/"summary.json",summary)
    print(json.dumps(summary),flush=True)


if __name__=="__main__":
    os.chdir(ROOT)
    with compute_slot("test whether private scouting observations change useful follow-up moves"):
        main()
