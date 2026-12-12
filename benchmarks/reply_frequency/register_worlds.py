"""Freeze the two moves and every privately compatible queen reply before any terminal games."""
from datetime import datetime, timezone
from pathlib import Path
import random
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation, position_key

IDENTIFIER = "sketch5-eight-queen-worlds-2026-11-14-v1"
DISCOVERY = "results/local-eight-queen-worlds-2026-11-14-v1"
ARCHIVE = "results/sketch5-compiled-small-pool-2026-11-14-rc1/population-auxiliary-118081001-white/game"


def register():
    base_name = "benchmarks/plans/sketch5-independent-search-disagreements-2026-11-14-v1.json"
    prior = read(ROOT/base_name)
    plan = {k:prior[k] for k in ("payload","rosterPlan","nativePython","python","maxSuffixPlies","branchWallSeconds","wallSeconds","resourceProfile","gpus","runner")}
    pins = {k:v for k,v in prior["hashes"].items() if k.endswith(".py") or k==plan["rosterPlan"]}
    for p in (base_name, "benchmarks/reply_frequency/register_worlds.py","scripts/learning/second_opinion_returns_worker.py","scripts/remote_second_opinion_returns.py"):
        pins[p] = sha(ROOT/p)
    remote = {k:v for k,v in prior["remoteHashes"].items() if k.startswith(plan["payload"]+"/") or "installation-manifest" in k}
    metrics = ROOT/ARCHIVE/"candidate.jsonl"
    replay = ROOT/ARCHIVE/"replay.json"
    import json
    decisions = [json.loads(l) for l in metrics.read_text().splitlines()]
    decision = decisions[-1]
    frames = read(replay)["frames"]
    assert decision["ply"] == 6 and decision["move"] == "c1e3" and decision["currentWorlds"] == 8
    remote.update({str(p.relative_to(ROOT)):sha(p) for p in (metrics,replay)})
    history = [f["white"] for f in frames[:7]]
    observed_moves = [f["move"] for f in frames[1:6]]
    board = FowBoard()
    for m in observed_moves:
        board.push_uci(m)
    roots = {position_key(FowBoard(fen)) for fen in decision["roots"]}
    moves = []
    for m in fow_moves(board):
        board.push(m)
        if position_key(board) in roots:
            assert observation(board,True)==history[-1]
            moves.append(m.uci())
        board.pop()
    assert len(set(moves)) == len(roots) == 8
    cases, jobs = {}, []
    for i, reply in enumerate(sorted(moves)):
        moveset = [*observed_moves, reply]
        prefix = [dict(move=m,elapsed=frames[j]["clocks"][j%2]+2.-frames[j+1]["clocks"][j%2]) for j,m in enumerate(moveset)]
        parent = ROOT/DISCOVERY/f"parent-{i:03}"
        save(parent/"prefix.json", prefix)
        pos = FowBoard()
        views = {"white":[], "black":[]}
        for j in range(7):
            for side in views:
                views[side].append(observation(pos, side=="white"))
            if j<6: pos.push_uci(moveset[j])
        assert views["white"]==history
        for side in views:
            seat=int(side=="black")
            save(parent/(side+"-private.json"),dict(side=side,observations=views[side],
                 ownMoves={str(j):moveset[j] for j in range(seat,6,2)},clock=frames[6]["clocks"][seat]))
        for f in parent.iterdir():
            pins[str(f.relative_to(ROOT))] = sha(f)
        case=dict(index=i,id=parent.name,side="white",ply=6,actions=["c1e3","c1d2"],rootSeconds=decision["decisionSeconds"],
                  originGame="one-indistinguishable-white-history",originSeed=118081001,originOpponent="auxiliary",hiddenReply=reply)
        rebuilt,_,_,_=position(dict(discovery=DISCOVERY),case)
        assert position_key(rebuilt) == position_key(pos)
        assert set(case["actions"]) <= {m.uci() for m in fow_moves(pos)}
        cases[str(i)] = case
        for rep in range(2):
            for opp in ("release","misty-resolve"):
                for action in (0,1):
                    jobs.append(dict(parent=i,repeat=rep,opponent=opp,action=action,seed=118900111+4*rep+16*i))
    random.Random(118902119).shuffle(jobs)
    for j,job in enumerate(jobs):
        job["index"]=j
    assert len(jobs)==64
    plan.update(id=IDENTIFIER,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
                output="results/"+IDENTIFIER,discovery=DISCOVERY,resources={"maximumWorkers":32},cases=cases,jobs=jobs,
                hashes=pins,remoteHashes=remote,diagnosticOnly=True,
                design="All eight compatible boards for one development information set. Each has the exact same full White transcript, "
                "hypothesis-specific Black transcript and same prior clock charges. Force Be3 versus Bd2, then use tournament actors and clocks. "
                "Two fresh paired seeds and two continuation opponents per board. Separate tables per opponent. Report uniform weights, "
                "the frozen neural and propensity posterior and the descriptive observed 12-game frequencies. Censored results give conservative bounds. "
                "One position, no interval or strength claim across positions. A robust development preference requires a positive expected difference "
                "under all four specified priors for both opponents and completion of all branches. Otherwise retain ambiguity. Never promote or fit on these outcomes.")
    save(ROOT/"benchmarks/plans"/(IDENTIFIER+".json"),plan)
    print(IDENTIFIER,len(jobs),moves)


if __name__=="__main__":
    with compute_slot("freeze every possible queen reply at the same private history"):
        register()
