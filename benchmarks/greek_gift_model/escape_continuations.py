"""Can submitted v7 convert an expert's immediate escape under continued fog play?"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import copy
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.expert_choice_study import audit_frames, live, replay_private_prefix
from benchmarks.greek_gift_model.hidden_reply_siblings import DATA, PANEL
from benchmarks.v7_opening_clocks import prepared_reply_study as base


def prepare_engine():
    directory = ROOT / "results/local-v7-prepared-replies-2026-11-22-v1"
    bundle = ROOT / "results/local-v7-live-terminal-roots-2026-11-22-v2"
    binary = directory / "pristine"
    pins = base.read(directory / "build.json")
    selected = base.read(ROOT / "submission/selected/current.json")
    assert selected["arenaVersion"] == 7 and base.hash_file(ROOT / selected["archive"]) == pins["archive"] == selected["sha256"]
    assert base.hash_file(binary) == pins["pristine"] and base.hash_file(base.ENGINE) == pins["stockfish"]
    assert all(base.hash_file(base.MODEL/n) == h for n,h in pins["models"].items())
    inference = bundle / "inference"
    assert all(base.hash_file(inference/n) == h for n,h in base.read(bundle/"manifest.json")["packagedPython"].items())
    os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(base.MODEL),
                      FOW_PRIOR_SCRIPT=str(inference/"benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_PYTHON=sys.executable, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    return binary,pins


def play(folder, binary, origin, seed):
    gid, side = origin["id"], origin["side"]
    endpoint = origin["cases"]["endpoint"]
    path = DATA / "replays" / (gid + ".json")
    assert base.hash_file(path) == origin["replay"]
    frames = base.read(path)["frames"]
    ply = endpoint["ply"]
    move, lost = endpoint["historical"], endpoint["native"]
    log = ROOT/"results/sketch5-v7-greek-attack-choices-2026-11-22-v1/histories"/gid/"native.jsonl"
    assert base.hash_file(log) == origin["trace"]
    archived = [json.loads(line) for line in log.read_text().splitlines()]
    assert archived[ply//2]["move"] == lost and frames[ply+1]["move"] == move
    case = dict(side=side, ply=ply, prefix=frames[:ply+1], postDecisionClocks=frames[ply+1]["clocks"],
                futureSeeds=[seed], native=move, expert=lost)
    dest = folder/f"{gid}-{seed}"
    dest.mkdir()
    with ExitStack() as scope:
        game, seats, decisions = replay_private_prefix({"stockfish":str(base.ENGINE)},case,binary,0,scope)
        for i in range(int(side=="black"),ply+1,2):
            if archived[i//2]["decisionSource"] == "search":
                assert decisions[i]["positions"] == archived[i//2]["positions"], (gid,i)
        assert decisions[-1]["positions"] == endpoint["private"]["boards"]
        assert seats[game.seat].context[1] == move
        fatal = copy.deepcopy(game)
        assert live.commit(fatal, {"move":lost}) is None
        defeat = live.end(fatal)
        assert defeat == dict(result="0-1" if side=="white" else "1-0",reason="King capturable",failedSide=None)
        audit_frames(dict(frames=fatal.frames,**defeat),800)
        base.save(dest/"prefix.json", dict(seed=seed,side=side,original=lost,alternative=move,
                  prefix=decisions,actualImmediateDefeat=defeat,source=origin["replay"]))
        assert live.commit(game,{"move":move}) is None and live.end(game) is None
        assert all(abs(a-b)<1e-5 for a,b in zip(game.clocks,case["postDecisionClocks"],strict=True))
        result = live.play(game,seats,800)
        if result is None:
            raise RuntimeError("Continuation reached the 800-ply research horizon")
        live.log_game(dest,"continuation",game,result)
        audit_frames(dict(frames=game.frames,**result),800)
        points = .5 if result["result"]=="1/2-1/2" else float((result["result"]=="1-0")==(side=="white"))
        record = dict(game=gid,seed=seed,side=side,points=points,remainingPlies=len(game.trace)-ply-1,
                      freshRecommendation=decisions[-1]["choice"],afterBank=case["postDecisionClocks"],**result)
        base.save(dest/"score.json",record)
        return record


def main(path):
    plan = base.read(path)
    ledger = PANEL/"earlier-worlds/labeled.json"
    origins = {r["id"]:r for r in base.read(ledger) if r["panel"]=="Greek Gift v30" and r["difference"]==1
               and "private" in r["cases"]["endpoint"]}
    assert set(origins) == set(plan["cases"])
    binary,pins = prepare_engine()
    folder = ROOT/plan["output"]
    folder.mkdir(exist_ok=False)
    base.save(folder/"manifest.json",dict(plan=base.hash_file(path),code=base.hash_file(Path(__file__)),
              inputs=pins,origins=base.hash_file(ledger)))
    rows=[]
    tasks = [(origins[gid],plan["firstSeed"]+100*i+j)
             for j in range(plan["trials"]) for i,gid in enumerate(plan["cases"])]
    with ThreadPoolExecutor(max_workers=plan["workers"]) as lanes:
        def run_task(task):
            return play(folder,binary,*task)
        for row in lanes.map(run_task,tasks):
            rows.append(row)
            print(json.dumps(row),flush=True)
    report=dict(rows=rows,byOrigin={gid:sum(r["points"] for r in rows if r["game"]==gid) for gid in origins},
                forfeits=[r for r in rows if r["failedSide"]])
    base.save(folder/"result.json",report)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    plan_path=parser.parse_args().plan
    with base.compute_slot(base.read(plan_path)["id"]):
        main(plan_path)
