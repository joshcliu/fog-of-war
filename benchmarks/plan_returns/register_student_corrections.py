"""Audit every student-history teacher query and register all eligible terminal interventions."""
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.correction_returns.branch import position
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read, save, sha

PLANS = ROOT / "benchmarks/plans"
NAME = "sketch5-student-correction-returns-2026-11-16-v1"
SEED = 184201501


def audit_query(q, i, case):
    source = ROOT/q["origins"]/case["teacherInput"]
    data = read(source)
    history = {key:data[key] for key in ("observations","ownMoves")}
    folder = ROOT/q["output"]/f"case-{i:03d}"
    report = read(folder/"answers.json")
    assert report["inputSha256"] == sha(source) == case["privateInputSha256"]
    assert len(report["answers"]) == 2
    for r, answer in enumerate(report["answers"]):
        assert answer["seed"] == q["querySeed"] + i*2 + r
        actor = folder/f"repeat-{r}"
        stream = viewrpc(actor)
        init, ready = next(stream)
        assert init == {"side":data["side"]} and ready["ready"]
        request, state = next(stream)
        assert request == dict(op="restore", seconds=120., **history)
        assert state["transcriptSha256"] == digest(history) and state["ply"] == case["ply"]
        assert state["observation"] == history["observations"][-1]
        assert case["studentMove"] in state["legal"] and state["worlds"] == answer["worlds"]
        usable = bool(state["complete"] and state["worlds"] and state["endpoint"] == case["ply"])
        assert usable == answer["usable"]
        if usable:
            request, decision = next(stream)
            assert request == dict(op="play",clock=data["clock"],increment=2.,iterations=None)
            assert decision["legal"] == state["legal"] and decision["observation"] == state["observation"]
            assert decision["move"] == decision["row"]["move"] == answer["move"] and answer["move"] in state["legal"]
            assert decision["row"]["source"] == answer["source"] and decision["seconds"] < data["clock"]
        else:
            assert answer["move"] is None and answer["source"] is None
        assert next(stream) == ({"op":"close"},{"closed":True}) and next(stream,None) is None
        assert read(actor/"exit.json")["returncode"] == 0
    answers = report["answers"]
    paired = all(a["usable"] for a in answers)
    correction = (paired and all(a["source"] in ("search","book") for a in answers)
                  and answers[0]["move"] == answers[1]["move"] != case["studentMove"])
    assert (paired,correction) == (report["paired"],report["correction"])
    return paired, answers[0]["move"] if correction else None


def build():
    query_plan = PLANS/"sketch5-student-history-search-teacher-2026-11-16-v1.json"
    q = read(query_plan)
    spec = read(PLANS/"student-history-search-teacher-2026-11-16-v1.json")
    anchor_path = PLANS/"sketch5-terminal-plan-anchors-2026-11-16-v1.json"
    anchor = read(anchor_path)
    template = read(PLANS/"sketch5-elite-action-returns-2026-11-16-v1.json")
    query_dir = ROOT/q["output"]
    assert read(query_dir/"protocol.json") == q
    selected = []
    restored = 0
    for i,case in enumerate(q["cases"]):
        paired, move = audit_query(q,i,case)
        restored += paired
        if move:
            selected.append((i,case,move))
    report = read(query_dir/"review.json")
    assert report["counts"] == dict(pairedRestored=restored,twoSeedCorrection=len(selected))
    assert restored >= 20 and len(selected) >= 12 and report["eligibleForPairedContinuations"]
    assert {row["side"] for _,row,_ in selected} == {"white","black"}
    assert {row["opponent"] for _,row,_ in selected} == set(q["collectionOpponents"])
    dest = ROOT/"results/local-student-correction-origins-2026-11-16-v1"
    path = PLANS/(NAME+".json")
    assert not path.exists()
    dest.mkdir(exist_ok=False)
    keys = ("python","payload","nativePython","rosterPlan","resourceProfile","branchWallSeconds","wallSeconds",
            "maxSuffixPlies","gpus","opponents","resources")
    p = {k:template[k] for k in keys}
    p.update(id=NAME,output="results/"+NAME,discovery=str(dest.relative_to(ROOT)),encoder=anchor["encoder"],
             weights=anchor["models"]["reward"],runner="benchmarks/plan_returns/student_correction_returns.py",
             returnSeed=SEED,repeats=4,gate=spec["continuations"],cases={},jobs=[])
    pins = dict(q["hashes"])
    for old in (template,anchor):
        for k,v in old["hashes"].items():
            if k.startswith(("benchmarks/","research/","scripts/","vendor/")):
                assert pins.get(k,v) == v
                pins[k] = v
    remote = {**q["remoteHashes"], **anchor["remoteHashes"]}
    def pin(f, collection=pins):
        if isinstance(f,str):
            f = ROOT/f
        k = str(f.relative_to(ROOT))
        actual = sha(f)
        assert collection.get(k,actual) == actual,k
        collection[k] = actual
    for f in (query_plan,anchor_path,p["encoder"],p["weights"],p["runner"],Path(__file__).resolve(),
              "research/observation_planner.py","benchmarks/plan_returns/student_fork_actor.py",
              "benchmarks/branch_iteration/audit_planner_returns.py",
              "results/local-student-fork-parity-2026-11-16-v1/review.json",
              "benchmarks/plans/student-fork-parity-2026-11-16-v1.json"):
        pin(f)
    pin(query_dir/"review.json",remote)
    for i in range(len(q["cases"])):
        pin(query_dir/f"case-{i:03d}"/"answers.json",remote)
    for i,case,move in selected:
        path_replay = ROOT/anchor["output"]/case["game"]/"game/replay.json"
        pin(path_replay,remote)
        frames = read(path_replay)["frames"]
        ply = case["ply"]
        folder = dest/case["game"]
        folder.mkdir()
        prefix = []
        for t in range(ply+1):
            who = t%2
            elapsed = frames[t]["clocks"][who] + 2. - frames[t+1]["clocks"][who]
            assert 0 <= elapsed < frames[t]["clocks"][who]
            if t < ply:
                prefix.append(dict(move=frames[t+1]["move"],elapsed=elapsed))
        save(folder/"prefix.json",prefix)
        for n,side in enumerate(("white","black")):
            private = dict(side=side,clock=frames[ply]["clocks"][n],observations=[x[side] for x in frames[:ply+1]],
                           ownMoves={str(j):prefix[j]["move"] for j in range(n,ply,2)})
            if side == case["side"]:
                assert private == read(ROOT/q["origins"]/case["teacherInput"])
            save(folder/(side+"-private.json"),private)
        for file in folder.iterdir():
            pin(file)
        origin = dict(index=i,id=case["game"],ply=ply,side=case["side"],studentMove=case["studentMove"],
                      originSeed=case["originSeed"],rootSeconds=elapsed,actions=[case["studentMove"],move])
        assert frames[ply+1]["move"] == origin["studentMove"]
        position(p,origin)
        p["cases"][str(i)] = origin
        for rep in range(4):
            for n,opp in enumerate(p["opponents"]):
                for action in range(2):
                    p["jobs"].append(dict(parent=i,opponent=opp,repeat=rep,action=action,
                          seed=SEED+100*i+4*rep+2*n, studentSeed=SEED+100000+100*i+rep))
    random.Random(SEED).shuffle(p["jobs"])
    first = p["jobs"][0]["opponent"]
    idx = next(j for j,row in enumerate(p["jobs"]) if row["opponent"]!=first)
    p["jobs"][1],p["jobs"][idx] = p["jobs"][idx],p["jobs"][1]
    for i,j in enumerate(p["jobs"]):
        j["index"] = i
    p.update(hashes=pins,remoteHashes=remote)
    assert len(p["jobs"]) == 16*len(selected)
    save(path,p)
    print(len(selected),"positions,",len(p["jobs"]),"registered continuations")


if __name__ == "__main__":
    build()
