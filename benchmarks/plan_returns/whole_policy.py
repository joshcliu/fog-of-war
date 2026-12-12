"""Learn which complete frozen search policy to play from a player's private history."""
from collections import Counter
from pathlib import Path
import json
import os
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position, qualify_resolve
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read, save, sha

POLICIES = ("release", "misty-resolve")


def private_features(views, white):
    """Only observations available to the deciding player through the switching turn."""
    own = "PNBRQK" if white else "pnbrqk"
    enemy = own.swapcase()
    now = views[-1]
    past = views[:-1]
    visible = lambda view: 64 - view.count("?")
    features = [float(white), (len(views)-1)/32, visible(now)/64,
                sum(map(visible,views))/len(views)/64,
                sum(any(view[k]!="?" for view in views) for k in range(64))/64,
                sum(a!=b for a,b in zip(now,past[-1]))/64]
    for symbol in own + enemy:
        features.append(now.count(symbol)/8)
    for symbol in enemy:
        features.append(max(view.count(symbol) for view in views)/8)
        turns_ago = next((i for i,view in enumerate(reversed(views)) if symbol in view), len(views))
        features.append(turns_ago/32)
    return features


def fit_router(plan, out, rows):
    cases = list(plan["cases"].values())
    matrix = np.array([c["features"] for c in cases], dtype=float)
    scores = np.zeros((len(cases), 2, plan["repeats"]))
    seen = set()
    for row in rows:
        j = row["job"]
        key = (j["parent"], POLICIES.index(j["opponent"]), j["repeat"])
        assert key not in seen and row["status"]=="complete"
        seen.add(key)
        white = cases[j["parent"]]["focalSide"]=="white"
        scores[key] = .5 if row["result"]=="1/2-1/2" else float((row["result"]=="1-0")==white)
    assert len(seen)==scores.size
    train = np.array([c["split"]=="train" for c in cases])
    mean, scale = matrix[train].mean(0), matrix[train].std(0).clip(.10)
    x = np.column_stack((np.ones(len(cases)), (matrix-mean)/scale))
    y = (scores[train,1]-scores[train,0]).mean(1)
    penalty = np.eye(x.shape[1]) * len(y) * .25
    penalty[0,0] = 0
    w = np.linalg.solve(x[train].T @ x[train] + penalty, x[train].T @ y)
    save(out/"router.json", dict(mean=mean.tolist(),scale=scale.tolist(),weights=w.tolist(),threshold=0.,
                               policies=POLICIES,trainingFamilies=int(sum(train))))
    choice = (x[~train] @ w > 0).astype(int)
    test = scores[~train]
    kept = test[np.arange(len(test)),choice].mean(1)
    diff = kept[:,None] - test.mean(2)
    draws = np.random.default_rng(plan["bootstrapSeed"]).integers(len(test),size=(10000,len(test)))
    intervals = np.quantile(diff[draws].mean(1),[.025,.975],axis=0)
    second = test[np.arange(len(test)),(test[:,1,0]>test[:,0,0]).astype(int),1]
    return dict(games=scores.size, byPhase={split:group.sum((0,2)).tolist() for split,group in
                (("train",scores[train]),("test",test))},policyOrder=POLICIES,heldOutDecisions=len(test),
                heldOutPoints=kept.sum()*plan["repeats"],maxPoints=len(test)*plan["repeats"],
                choseResolve=int(choice.sum()),gain=diff.mean(0).tolist(),paired95=intervals.tolist(),
                repeatZeroSelectsRepeatOnePoints=float(second.sum()),
                eligibleForFreshFullGames=bool((intervals[0]>0).all() and 0<choice.sum()<len(choice)),
                playingStrengthEstablished=False)


def study(path):
    p = read(path)
    out = ROOT / p["output"]
    with compute_slot(p["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        artifacts = pins(p)
        artifacts.update(roster_pins(p))
        verify(artifacts)
        save(out/"pins.json",artifacts)
        for i,c in enumerate(p["cases"].values()):
            assert c["index"]==i and c["focalSide"]!=c["side"]
            board, _, _, _ = position(p,c)
            board.push_uci(c["actions"][0])
            # Only the focal player's authentic stream goes into the routing model.
            inputs = read(ROOT/p["discovery"]/c["id"]/"decision-private.json")
            from referee import observation
            assert inputs["side"]==c["focalSide"] and inputs["observations"][-1]==observation(board,board.turn)
            assert c["features"]==private_features(inputs["observations"],board.turn)
        hw = hardware(p)
        save(out/"hardware.json",hw)
        execution.LANES = hw["lanes"]
        slots = out/"startup-slots"
        slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch()
        parity = out/"parity"
        parity.mkdir()
        affinity = os.sched_getaffinity(0)
        try:
            os.sched_setaffinity(0,hw["lanes"][0])
            qualify_resolve(p,parity,slots)
        finally:
            os.sched_setaffinity(0,affinity)
        def run(i,lane):
            folder = out/f"branch-{i:04d}"
            folder.mkdir(exist_ok=False)
            cmd = [ROOT/p["python"],"-B",ROOT/"benchmarks/correction_returns/branch.py",path,str(i)]
            receipt = execution.run_logged(cmd,folder/"execution",lane,timeout=p["branchWallSeconds"],slot_fd=fd)
            if receipt["returncode"]:
                return dict(index=i,ok=False,exit=receipt["returncode"])
            # This audits every private RPC, move, clock, terminal and process exit.
            wire_check(p,out,p["jobs"][i])
            return dict(index=i,ok=True)
        def record(row):
            with (out/"progress.jsonl").open("a") as stream:
                stream.write(json.dumps(row)+"\n")
        for indices in (range(2),range(2,len(p["jobs"]))):
            finished = schedule(indices,hw["lanes"][:len(indices)],run,record)
            assert len(finished)==len(indices) and all(r["ok"] for r in finished), finished[-2:]
        rows = [read(out/f"branch-{j['index']:04d}"/"result.json") for j in p["jobs"]]
        verify(artifacts)
        save(out/"review.json",fit_router(p,out,rows))


if __name__=="__main__":
    study(Path(sys.argv[1]).resolve())
