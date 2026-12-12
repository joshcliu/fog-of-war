"""Qualify the archive on complete Linux games and confirm live scoring."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_tactical_sampler.package_release import build,digest,JOB,NAME
from benchmarks.v6_tactical_sampler.verify_release import SIDES,check_native,check_scores,scorer_env


def run(plan_path):
    p=json.loads(plan_path.read_text())
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path,out/"protocol.json")
    for name,sha in (p["hashes"] | p["remoteHashes"]).items():
        assert digest((ROOT/name).read_bytes())==sha,name
    match=json.loads((ROOT/"benchmarks/plans"/(JOB+".json")).read_text())
    original=ROOT/match["frozenExperiment"]
    python=ROOT/match["modelPython"]
    with tempfile.TemporaryDirectory(dir=out) as temp:
        scratch=Path(temp)
        archive=scratch/NAME
        assert build(archive)==p["archiveSHA256"]
        package=scratch/"pkg"
        with ZipFile(archive) as z:z.extractall(package)
        env=os.environ.copy()
        env.pop("PYTHONPATH",None)
        env["PATH"]=str(python.parent)+os.pathsep+env["PATH"]
        subprocess.run(["bash",package/"build.sh"],cwd=scratch,env=env,check=True)
        with patch.dict(os.environ,env,clear=True):
            source_env=scorer_env(ROOT,python)
            source_env["FOW_PRIOR_MODEL"]=str(original/"model")
            packed_env=scorer_env(package,python)
            versions=subprocess.check_output([python,"-c","import sys,numpy;print(sys.version.split()[0],numpy.__version__)"],text=True).strip()
            parity={}
            for side in SIDES:
                a=check_scores("original",source_env,side,scratch)
                b=check_scores("packaged",packed_env,side,scratch)
                assert a==b
                choices=check_native(side,[(original/"brain",ROOT/match["stockfish"],source_env),
                                           (package/"bin/brain",package/"bin/stockfish14",packed_env)])
                parity[side]=dict(privateRequests=len(a),scores=len(a)*8,choiceRows=choices)
            shared.save(out/"parity.json",dict(software=versions,parity=parity))
            allocation=shared.hardware(match["resources"],2)
            lanes=allocation["lanes"]
            assert len(lanes)>=2
            shared.save(out/"allocation.json",allocation)
            def play(arg):
                slot,side=arg
                os.sched_setaffinity(0,lanes[slot])
                metrics=out/(side+".jsonl")
                seed=p["firstSeed"]+slot
                # Run under exactly the packaged entry point. Use the prior submitted v6 as opponent.
                bot=["bash",str(package/"run.sh"),"--seed",str(seed),"--metrics",str(metrics)]
                opponent=[sys.executable,"-Bu",str(ROOT/"benchmarks/v5_deadline_reserve/player.py"),
                    "--role","candidate","--seed",str(seed+100),"--brain",str(ROOT/match["reserveBrain"]),
                    "--engine",str(ROOT/match["stockfish"])]
                cmds=(bot,opponent) if side=="white" else (opponent,bot)
                game=referee.run_match(*cmds,base=180,increment=2,match_id="release-"+side)
                shared.save(out/(side+"-replay.json"),game)
                audit_replay(game,[180,2])
                assert not game.get("failedSide"),(side,game.get("reason"))
                rows=[json.loads(line) for line in metrics.read_text().splitlines()]
                moves=[fr["move"] for fr in game["frames"][1+slot::2]]
                assert len(moves)-1<=len(rows)<=len(moves) and [r["move"] for r in rows]==moves[:len(rows)]
                search=[r for r in rows if r["decisionSource"]=="search"]
                assert len(search)>=3 and all(r["tacticalEnabled"] for r in search)
                report=dict(plies=len(game["frames"])-1,result=game["result"],reason=game["reason"],
                            privateTurns=len(rows),scoredTurns=sum(r["sampleCandidates"]>0 for r in search),
                            swaps=sum(r["tacticalSwaps"] for r in search),samplerTimeouts=sum(r["samplerExpired"] for r in search))
                shared.save(out/(side+"-completed.json"),report)
                return side,report
            previous=Path.cwd()
            os.chdir(scratch)
            try:
                with ThreadPoolExecutor(2) as pool:games=dict(pool.map(play,enumerate(SIDES)))
            finally:os.chdir(previous)
            assert sum(r["scoredTurns"] for r in games.values())>0
    report=dict(sha256=p["archiveSHA256"],software=versions,privateParity=parity,playing=games)
    shared.save(out/"verified.json",report)
    print(json.dumps(games),flush=True)


if __name__=="__main__":
    with compute_slot("Qualify Tactical 32 release in two full 180+2 games"):
        run(Path(sys.argv[1]).resolve())
