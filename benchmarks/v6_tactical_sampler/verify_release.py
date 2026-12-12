"""Verify a standalone Tactical 32 submission against the frozen research program."""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.contracts import history
from benchmarks.v6_tactical_sampler.package_release import build, digest, JOB, NAME

SIDES = ("white","black")


def scorer_env(directory, python):
    return dict(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0",
                FOW_PRIOR_SCRIPT=str(directory/"benchmarks/v6_tactical_sampler/server.py"),
                FOW_PRIOR_MODEL=str(directory/"model"), FOW_PRIOR_PYTHON=str(python))


def check_scores(arm, env, side, scratch):
    messages = []
    ack = 0
    for i,(actual,views,_) in enumerate(history(side=="white")):
        events = ([] if actual=="-" else [actual]) + views
        # Synthetic hypotheses exercise relative scores without passing ground truth.
        hidden = [s for s in range(64) if views[-1][s if side=="white" else s^56]=="?"]
        variants = []
        for j,pos in enumerate(hidden[:8]):
            board = ["0"]*64
            board[pos] = "6"
            board[hidden[-1-j]] = "4"
            variants.append("".join(board))
        assert len(variants)==8
        messages.append(" ".join([str(ack),str(time.monotonic()+120),str(len(events)),*events,*variants]))
        ack+=len(events)
    run = subprocess.run([env["FOW_PRIOR_PYTHON"],"-Bu",env["FOW_PRIOR_SCRIPT"],side[0],env["FOW_PRIOR_MODEL"]],
                         cwd=scratch,input="\n".join(messages)+"\n",text=True,capture_output=True,
                         env=os.environ|env,check=True,timeout=30)
    rows = run.stdout.splitlines()
    assert rows[0]=="ready" and len(rows)==1+len(messages), (arm,rows,run.stderr)
    assert all(len(line.split())==9 for line in rows[1:]) and any(len(set(line.split()[1:]))>1 for line in rows[1:])
    return rows[1:]


def check_native(side, locations):
    workers = []
    fields = ("choice","positions","rootWorlds","iterations","expansions","strategy","tacticalEnabled","sampleCandidates","tacticalSwaps")
    comparisons = []
    try:
        for brain,engine,env in locations:
            args = SimpleNamespace(brain=str(brain),engine=str(engine),seed=2382100199,rounds=2)
            with patch.dict(os.environ,env):
                workers.append(Worker(args,"candidate",side[0]))
        for n,(actual,views,legal) in enumerate(history(side=="white"),1):
            if n>4: break
            end = time.monotonic()+60
            packet = wire(n,actual,"-",180,end,views)
            answers=[]
            for worker in workers:
                worker.send(packet)
                answers.append(worker.read(end))
            a,b=answers
            assert a["choice"] in legal and all(a[k]==b[k] for k in fields), (side,n,{k:(a[k],b[k]) for k in fields if a[k]!=b[k]})
            assert a["tacticalEnabled"]
            comparisons.append({k:a[k] for k in fields if k!="strategy"})
    finally:
        for worker in workers: worker.close()
    return comparisons


def run(plan_path):
    plan = json.loads(plan_path.read_bytes())
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path,out/"protocol.json")
    pins = plan["hashes"] | plan["remoteHashes"]
    assert all(digest((ROOT/path).read_bytes())==sha for path,sha in pins.items())
    match = json.loads((ROOT/"benchmarks/plans"/(JOB+".json")).read_bytes())
    frozen = ROOT/match["frozenExperiment"]
    python = ROOT/match["modelPython"]
    with tempfile.TemporaryDirectory(dir=out) as d:
        scratch=Path(d)
        archive=scratch/NAME
        assert build(archive)==plan["archiveSHA256"]
        package=scratch/"package"
        with ZipFile(archive) as z: z.extractall(package)
        env=os.environ.copy()
        env.pop("PYTHONPATH",None)
        env["PATH"]=str(python.parent)+os.pathsep+env["PATH"]
        subprocess.run(["bash",package/"build.sh"],cwd=scratch,env=env,check=True)
        source_env=scorer_env(ROOT,python)
        source_env["FOW_PRIOR_MODEL"]=str(frozen/"model")
        packed_env=scorer_env(package,python)
        scores={}; checks={}; smoke={}
        with patch.dict(os.environ,env,clear=True):
            versions=subprocess.check_output([python,"-c","import sys,numpy;print(sys.version.split()[0], numpy.__version__)"],text=True).strip()
            for side in SIDES:
                a=check_scores("source",source_env,side,scratch)
                b=check_scores("archive",packed_env,side,scratch)
                assert a==b
                scores[side]=dict(requests=len(a),scores=len(a)*8,sha256=digest("\n".join(a).encode()))
                checks[side]=check_native(side,[
                    (frozen/"brain",ROOT/match["stockfish"],source_env),
                    (package/"bin/brain",package/"bin/stockfish14",packed_env)])
                label=side+"-match"
                metrics=out/(label+".jsonl")
                argv=["bash",str(package/"run.sh"),"--seed",str(2383100201+SIDES.index(side)),"--metrics",str(metrics)]
                opponent=[sys.executable,str(ROOT/"vendor/mit-starter/baseline.py"),"--seed","2383100203"]
                cmds=(argv,opponent) if side=="white" else (opponent,argv)
                previous=Path.cwd()
                try:
                    os.chdir(scratch)
                    result=referee.run_match(*cmds,base=180,increment=2,max_plies=12,match_id=label)
                finally:
                    os.chdir(previous)
                (out/(label+"-replay.json")).write_text(json.dumps(result))
                assert not result.get("failedSide"),(result.get("reason"),result.get("privateDiagnostics"))
                audit_frames(result,12)
                rows=[json.loads(x) for x in metrics.read_text().splitlines()]
                moves=[f["move"] for f in result["frames"][1+SIDES.index(side)::2]]
                assert len(moves)-1<=len(rows)<=len(moves) and [r["move"] for r in rows]==moves[:len(rows)]
                eligible=[r for r in rows if r["decisionSource"]=="search"]
                assert len(eligible)>=3 and all(r["tacticalEnabled"] for r in eligible)
                smoke[side]=dict(plies=len(result["frames"])-1,logged=len(rows),reason=result["reason"],
                                 sources=dict(Counter(r["decisionSource"] for r in rows)),
                                 scoredTurns=sum(r["sampleCandidates"]>0 for r in eligible))
            assert sum(row["scoredTurns"] for row in smoke.values())>0
    report=dict(sha256=plan["archiveSHA256"],software=versions,privateScores=scores,fixedWork=checks,entryPoint=smoke)
    (out/"verified.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report),flush=True)


if __name__=="__main__":
    with compute_slot("Linux qualification of the standalone Tactical 32 submission"):
        run(Path(sys.argv[1]).resolve())
