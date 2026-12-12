"""Stress a single, observation-contingent plan against a private tactical defender."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from ctypes import POINTER, byref, c_char_p, c_double, c_int
from pathlib import Path
from statistics import mean, median
import json
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import numpy as np
import chess
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.history_plans import RATES, MODEL, root_weights, tracker, weighted_solver
from benchmarks.strategic_options.policy import Options, Recommendation, safe_menu, strings
from benchmarks.strategic_options.reply_forecasts import PLAN
from benchmarks.strategic_options.reserve_panel import LIBRARY
from benchmarks.strategic_options.survey import HERE, model_paths
from benchmarks.submission_composition.study import read, save, sha

DESIGN = HERE/"refutation-design.json"
OUT = ROOT/"results"/read(DESIGN)["id"]


class Defender:
    def __init__(self, library):
        self.engine = Options(library,*model_paths())
        lib = self.engine.lib
        lib.refutation_witness.argtypes = [c_char_p,POINTER(c_double),POINTER(c_double),POINTER(c_int),POINTER(c_int),c_int]
        lib.refutation_value.argtypes = [POINTER(c_char_p),c_int,c_char_p,c_char_p,
            POINTER(c_double),POINTER(c_double),POINTER(c_double),POINTER(Recommendation),c_int,c_int,c_double,POINTER(c_double)]

    def witness(self, board):
        keys, scores = (c_int*512)(), (c_int*512)()
        n = self.engine.lib.refutation_witness(board.fen(en_passant="fen").encode(),self.engine.odds,self.engine.head,
                                               keys,scores,len(keys))
        assert n > 0
        return {chess.Move(k&63,(k>>6)&63,(k>>12) or None).uci():scores[i] for i,k in enumerate(keys[:n])}

    def values(self, roots, weights, view, move, nominal):
        policies = nominal["byView"]
        rows = (Recommendation*len(policies))()
        for row, (key,(next_move,mass)) in zip(rows, policies.items(),strict=True):
            first,second = key.split("|")
            row.first,row.second,row.move,row.mass = first.encode(),second.encode(),next_move.encode(),mass
        values = []
        for stress in (0,1):
            stats = (c_double*3)()
            status = self.engine.lib.refutation_value(strings(roots),len(roots),view.encode(),move.encode(),
                (c_double*len(weights))(*weights),self.engine.odds,self.engine.head,rows,len(rows),stress,15.,stats)
            assert status == 1
            values.append(list(stats))
        assert abs(values[0][0]-nominal["value"]) < 1e-9
        return dict(nominal=values[0][0],defended=values[1][0],rootTrigger=values[1][1],
                    leafTrigger=values[1][2],observations=len(policies))


def mechanics(model):
    loot = FowBoard("8/7k/8/3q4/3Q1N2/8/8/K7 w - - 0 1")
    poison = FowBoard("8/7k/4p3/3q4/3Q1N2/8/8/K7 w - - 0 1")
    twin = FowBoard("8/8/7k/3q4/3Q1N2/8/8/K7 w - - 0 1")
    assert observation(loot,True)==observation(twin,True)
    a,b,c = [model.witness(s) for s in (loot,poison,twin)]
    assert a == c and a["d4d5"] == 9 and b["d4d5"] == 1, (a,b,c)
    example = read(ROOT/"results/local-history-plan-reached-views-2026-11-17-v1/rook-promotion.json")
    board = FowBoard(example["trueFenAuditOnly"])
    for move in ("e8e1","a1e1","a2a1q"):
        board.push_uci(move)
    score = model.witness(board)
    assert score["e1a1"] == max(score.values()) == 9
    return dict(freeQueen=9,poisonedQueen=1,hiddenTwins=len(a),promotionWitness="e1a1",gain=9)


def calculate(case):
    if "abstain" in case:
        return {k:v for k,v in case.items() if k not in ("row","views")}
    model = Defender(OUT/"refutation.so")
    prior = tracker(case["side"]=="white")
    for view in case["views"]: prior.observe(view)
    row = case["row"]
    roots = row["roots"]
    view = case["views"][-1]
    weights = root_weights(prior,roots)
    solver = weighted_solver(model.engine,weights)
    values = []
    start=monotonic()
    for act in case["actions"]:
        solved,reason = solver.evaluate(roots,view,act,monotonic()+15.)
        if solved is None:
            return dict(id=case["id"],actions=case["actions"],abstain=reason)
        values.append(model.values(roots,weights,view,act,solved))
    gains = {k:values[1][k]-values[0][k] for k in ("nominal","defended")}
    allowed = case["actions"][1] in safe_menu(row)
    return dict(id=case["id"],actions=case["actions"],values=values,gains=gains,allowed=allowed,roots=len(roots),
                nominal=int(allowed and gains["nominal"]>=.03),robust=int(allowed and min(gains.values())>=.03),
                seconds=monotonic()-start)


def supply(plans):
    seen, seeds = set(),set()
    cases = {}
    paths = set()
    for cohort, p in plans.items():
        group = "development" if cohort==read(PLAN)["id"] else "transfer"
        records = cases.setdefault(group,[])
        for idx,c in p["cases"].items():
            if c["opening"] in seen or c["originSeed"] in seeds:continue
            seen.add(c["opening"]);seeds.add(c["originSeed"])
            folder = ROOT/c["sourceFolder"]
            role = c["proposal"].get("traceRole","candidate")
            launch, replays, trace = folder/(role+".launch.json"),folder/"replay.json",folder/(role+".jsonl")
            paths.update((launch,replays,trace))
            replay = read(replays)
            row = next((r for r in map(json.loads,trace.read_text().splitlines()) if r["ply"]==c["ply"]),None)
            views = [f[c["side"]] for f in replay["frames"][:c["ply"]+1]]
            ident = cohort+"/"+idx
            item = dict(id=ident,side=c["side"],actions=c["actions"])
            if (not row or not row.get("roots") or row["move"]!=c["actions"][0]
                    or read(launch)["candidate"]!=replay[c["side"]]):
                item["abstain"] = "no verified acting roots"
            else:
                assert c["ply"]%2==int(c["side"]=="black") and replay["frames"][c["ply"]+1]["move"]==row["move"]
                assert all(observation(FowBoard(f),c["side"]=="white")==views[-1] for f in row["roots"])
                if not any(not b.is_attacked_by(b.turn,b.king(not b.turn)) and b.halfmove_clock<100
                           for b in map(FowBoard,row["roots"])):
                    item["abstain"]="no live root"
                else:
                    item.update(row=row,views=views)
            records.append(item)
    return cases,paths


def summarize(rows,plans):
    selected = {r["id"]:r for r in rows}
    results = defaultdict(lambda:defaultdict(dict))
    for name,p in plans.items():
        folder=ROOT/p["output"]
        for j in p["jobs"]:
            ident=name+"/"+str(j["parent"])
            if ident not in selected:continue
            game=read(folder/f"branch-{j['index']:04d}"/"result.json")
            assert game["status"]=="complete" and game["job"]==j
            side=p["cases"][str(j["parent"])]["side"]
            pts=.5 if game["result"]=="1/2-1/2" else float((side=="white")==(game["result"]=="1-0"))
            pair=results[ident][j["opponent"],j["repeat"]]
            assert j["action"] not in pair
            pair[j["action"]]=pts
    totals=defaultdict(Counter)
    changes=defaultdict(list)
    profiles={}
    for ident,row in selected.items():
        vals=defaultdict(Counter)
        for (op,_),pair in results[ident].items():
            assert set(pair)=={0,1}
            for arm in ("native","nominal","robust"):
                pts=pair[row.get(arm,0)]
                totals[op][arm]+=pts
                vals[op][arm]+=pts
            vals[op]["n"]+=1
            totals[op]["n"]+=1
        assert set(vals)=={"release","misty-resolve"}
        profiles[ident]=dict(vals)
        for other in ("native","nominal"):
            changes[other].append(mean((v["robust"]-v[other])/v["n"] for v in vals.values()))
    rng=np.random.default_rng(91717)
    intervals={}
    for other,delta in changes.items():
        array=np.array(delta)
        ci=np.quantile(array[rng.integers(len(delta),size=(20000,len(delta)))].mean(axis=1),[.025,.975])
        intervals[other]=dict(gain=mean(delta),ci=ci.tolist())
    summary=dict(families=len(rows),changed=sum(r.get("robust",0) for r in rows),
        nominalChanges=sum(r.get("nominal",0) for r in rows),abstentions=dict(Counter(r["abstain"] for r in rows if "abstain" in r)),
        points=dict(totals),paired=intervals)
    summary["passed"]=bool(summary["changed"]>=6 and intervals["native"]["ci"][0]>0
        and all(v["robust"]>max(v["native"],v["nominal"]) for v in totals.values()))
    return dict(summary,origins=profiles)


def main():
    spec=read(DESIGN)
    OUT.mkdir(exist_ok=False)
    save(OUT/"protocol.json",spec)
    source=LIBRARY.with_suffix(".cpp")
    built=OUT/"refutation.cpp"
    built.write_text(source.read_text()+'\n#include "defender_refutation.hpp"\n')
    subprocess.run(["c++","-O3","-std=c++17","-shared","-fPIC","-I",HERE,built,"-o",OUT/"refutation.so"],check=True)
    save(OUT/"mechanics.json",mechanics(Defender(OUT/"refutation.so")))
    paths=[PLAN,*(ROOT/"results"/s/"protocol.json" for s in spec["transfer"])]
    plans={p["id"]:p for p in map(read,paths)}
    cases,inputs=supply(plans)
    inputs.update([Path(__file__),DESIGN,HERE/"defender_refutation.hpp",source,OUT/"refutation.so",RATES,MODEL,*model_paths(),*paths])
    save(OUT/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in sorted(inputs)})
    with ProcessPoolExecutor(max_workers=5) as pool:
        for group,panel in cases.items():
            results=list(pool.map(calculate,panel))
            save(OUT/(group+"-choices.json"),results)
    for group in cases:
        choices=OUT/(group+"-choices.json")
        result=summarize(read(choices),plans)
        save(OUT/(group+"-review.json"),dict(result,choiceHash=sha(choices)))
        print(group,{k:v for k,v in result.items() if k!="origins"},flush=True)


if __name__=="__main__":
    with compute_slot("calibrate stored private plans against a searching tactical defender"):
        main()
