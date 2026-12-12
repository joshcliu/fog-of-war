"""Keep the official failure and independently audit every completed continuation."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice.study import is_wide
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read,save,sha

PLAN = ROOT/"benchmarks/plans/sketch5-exchange-choice-2026-11-18-v1.json"
OUT = ROOT/"results/local-exchange-choice-failure-review-2026-11-18-v1"


def audit_job(task):
    plan, archive, job = task
    case = plan["cases"][str(job["parent"])]
    branch = archive/f"branch-{job['index']:04d}"
    result = read(branch/"result.json")
    sources = wire_check(plan, archive, job)
    incidents = []
    for side in ("white", "black"):
        actor = "release" if side==case["side"] else job["opponent"]
        args = read(branch/side/"command.json")
        assert args[args.index("--payload")+1].endswith("/"+plan["defenders"][actor])
        for call, reply in viewrpc(branch/side):
            if call.get("op")!="play":
                continue
            r = reply["row"]
            assert is_wide(r) == (actor=="rc4")
            u = r["uci"]
            if r["error"] or u["restarts"] or u["hardKills"]:
                incidents.append(dict(branch=job["index"], actor=actor, side=side, ply=r["ply"],
                                      move=r["move"],source=r["source"],error=r["error"],restarts=u["restarts"],
                                      hardKills=u["hardKills"], worlds=r["currentWorlds"],roots=len(r["roots"]),
                                      passes=r["iterations"],budget=r["budgetSeconds"], decisionSeconds=r["decisionSeconds"],
                                      retained=r["completedPolicyRetained"],retainedStage=r.get("retainedCommitStage")))
    win = {"1-0":float(case["side"]=="white"), "0-1":float(case["side"]=="black"), "1/2-1/2":.5}
    return dict(job=job,point=win[result["result"]],receipt=result["receipt"],sources=sources,
                incidents=incidents,reason=result["reason"],result=result["result"])


def contrast(pairs, original, proposed, seed):
    groups = defaultdict(list)
    by_op = defaultdict(lambda:[0.,0.])
    uncertain = 0
    for (index,op,_), arms in pairs.items():
        if index not in original:
            continue
        a,b = original[index], proposed[index]
        x,y = arms[a]["point"],arms[b]["point"]
        by_op[op][0] += x
        by_op[op][1] += y
        groups[index].append(y-x)
        if a != b:
            uncertain += bool(arms[a]["incidents"]) + bool(arms[b]["incidents"])
    scores = [np.mean(g) for g in groups.values()]
    assert all(len(g)==4 for g in groups.values())
    rng = np.random.default_rng(seed)
    boot = rng.choice(scores,(20000,len(scores))).mean(1)
    gain = float(np.mean(scores))
    radius = uncertain/(4*len(scores))
    return dict(families=len(scores), perOpponent=2*len(scores), originalAndProposedPoints=by_op,
                meanGain=gain,paired95=np.quantile(boot,[.025,.975]).tolist(),
                affectedDifferingArmReturns=uncertain,
                conservativeGainRangeIfOnlyFlaggedOutcomesChanged=[gain-radius,gain+radius])


def main():
    p = read(PLAN)
    root = ROOT/p["output"]
    assert (root/"failure.json").exists() and not (root/"review.json").exists() and read(root/"protocol.json")==p
    pins = read(root/"pins.json")
    assert pins=={**p["hashes"],**p["remoteHashes"]}
    available = [k for k in pins if (ROOT/k).is_file()]
    assert all(sha(ROOT/k)==pins[k] for k in available)
    progress = [json.loads(l) for l in (root/"progress.jsonl").read_text().splitlines()]
    assert len(progress)==256 and {r["index"] for r in progress if r["ok"]}==set(range(256))
    with ProcessPoolExecutor(6) as pool:
        rows=list(pool.map(audit_job, [(p,root,j) for j in p["jobs"]],chunksize=4))
    pairs=defaultdict(dict)
    issues=[]
    sources=Counter()
    for r in rows:
        j=r["job"]
        key=j["parent"],j["opponent"],j["repeat"]
        assert j["action"] not in pairs[key]
        pairs[key][j["action"]]=r
        issues.extend(r["incidents"]);sources.update(r["sources"])
    assert len(pairs)==128 and issues
    for a in pairs.values():
        assert a[0]["receipt"]==a[1]["receipt"] and a[0]["job"]["seed"]==a[1]["job"]["seed"]
    native={i:0 for i in range(32)}
    alternative={i:1 for i in range(32)}
    d=read(ROOT/"benchmarks/exchange_choice/learned_choice_design.json")
    choices_path=ROOT/"results"/d["id"]/"choices.json"
    choices=read(choices_path)
    assert choices["branchSha256"]==sha(PLAN) and choices["decisionGatePassed"]
    assert len(choices["cases"])==31 and all(r["index"]!=d["excludedOrigin"] for r in choices["cases"])
    learned={}
    cases=[]
    for r in choices["cases"]:
        i=r["index"]
        c=p["cases"][str(i)]
        selected=int(r["timely"] and r["values"][1]-r["values"][0]>d["threshold"])
        assert c["originSeed"]==r["origin"] and c["actions"]==r["actions"] and selected==r["selected"]
        learned[i]=selected
        cases.append(dict(index=i, choose=selected, points={o:[sum(pairs[i,o,t][a]["point"] for t in range(2))
                                                               for a in (0,1)] for o in p["opponents"]}))
    scores=dict(exchangeVsNative=contrast(pairs,native,alternative,p["seedBase"]+93),
                learnedVsNative=contrast(pairs,{i:0 for i in learned},learned,d["seed"]+27),
                learnedVsExchange=contrast(pairs,{i:1 for i in learned},learned,d["seed"]+27))
    report=dict(status="official integrity gate failed; descriptive outcomes only", eligibleForGames=False,
                games=len(rows),cleanProcessExits=2*len(rows),wireVerifiedPlies=sources.total(),
                sources=dict(sources),incidents=issues,scores=scores,cases=cases,registeredPins=len(pins),localPins=len(available),
                terminalReasons=dict(Counter(r["reason"] for r in rows)),registeredPlan=sha(PLAN),sealedChoices=sha(choices_path),
                failedReceipt=sha(root/"failure.json"),reviewCode=sha(Path(__file__)))
    path=OUT/"review.json"
    if path.exists():
        assert read(path)==report
    else:
        save(path,report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("cases","sources")}))


if __name__=="__main__":
    with compute_slot("audit all 256 completed branches after the official zero-error gate failed"):
        main()
