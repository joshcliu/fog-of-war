"""Qualify a runnable packed v6 and compare recovery at actual private decision boundaries."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_compact_reserve import player


def smoke(p,out):
    original=ROOT/p["base"]/"brain.cpp"
    release=out/"release-brain"
    subprocess.run(["c++","-O3","-pthread","-std=c++17",original,"-o",release],check=True)
    receipts=[]
    for spec in p["fixtures"]:
        private=(ROOT/spec["wire"]).read_text()
        ops=[s for s in private.splitlines() if s not in ("begin","turn","last")]
        proc=subprocess.run([out/"recover","control",spec["side"],str(spec["seed"]),"160","64","64","180"],
            input="\n".join(ops)+"\n",text=True,capture_output=True,timeout=90,check=True)
        contract=json.loads(proc.stdout)
        prefix=[]
        for binary,setting in [(release,"0"),(out/"brain","0"),(out/"brain","1")]:
            args=SimpleNamespace(brain=str(binary),seed=spec["seed"],engine=str(ROOT/p["stockfish"]),rounds=6)
            with patch.dict(os.environ,{"FOGITOS_PACKED_RESERVE":setting}):
                w=Worker(args,"candidate",spec["side"][0])
            try:
                rows=[];views=[];turn=1
                for line in ops:
                    if line.startswith("move "):
                        w.send(wire(turn,"-",line[5:],180,time.monotonic()+30,views));r=w.read(time.monotonic()+30)
                        assert r["choice"]==line[5:]
                        rows.append({k:r[k] for k in ("choice","strategy","rootWorlds","carriedWorlds","positions","expansions","iterations")})
                        turn+=1;views=[]
                        if turn>6:break
                    else:views.append(line)
                prefix.append(rows)
            finally:w.close()
        assert len(prefix[0])==6 and prefix[0]==prefix[1]==prefix[2]
        assert contract["generations"]>=2 and contract["cursorComparisons"]>=4 and contract["endpointsCompared"]>0
        receipts.append(dict(case=spec["id"],parityTurns=len(prefix[0]),**contract))
    shared.save(out/"contract.json",dict(ok=True,receipts=receipts))


def one(p,spec,out):
    dest=out/spec["id"]
    prepared=(ROOT/spec["wire"]).read_text()
    rows=[]
    for mode in spec["order"]:
        width=491520 if mode=="packed" else 262144
        cmd=[out/"recover",mode,spec["side"],str(spec["nativeSeed"]),"4000000","262144",str(width),str(spec["bank"])]
        proc=subprocess.run(cmd,input=prepared,text=True,capture_output=True,timeout=p["singleReplaySeconds"])
        (dest/(mode+".stderr")).write_text(proc.stderr)
        if proc.returncode:raise RuntimeError(f"{mode} failure: {proc.stderr[-400:]}")
        row=json.loads(proc.stdout)
        if row["firstEmptyDecision"]!=spec["decision"]:raise ValueError("baseline/private trigger drift")
        rows.append(dict(mode=mode,**row))
    shared.save(dest/"result.json",dict(ok=True,id=spec["id"],historical=spec["originalRecovered"],arms=rows))


def run(path,p):
    for name,h in (p["hashes"]|p.get("remoteHashes",{})).items():
        if shared.sha(ROOT/name)!=h:raise ValueError(f"Pinned input changed: {name}")
    out=ROOT/p["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    player.build(ROOT/p["base"],out)
    shared.save(out/"build.json",dict(brain=shared.sha(out/"brain"),probe=shared.sha(out/"recover"),
                sources={f.name:shared.sha(f) for f in (out/"sources").iterdir() if f.is_file()}))
    smoke(p,out)
    if p["machine"]=="Mac":return
    alloc=shared.hardware(p["resources"],len(p["cases"]))
    shared.save(out/"allocation.json",alloc);shared.bounded.LANES=alloc["lanes"]
    def case(spec,lane):
        dest=out/spec["id"];dest.mkdir(exist_ok=False)
        shared.save(dest/"spec.json",spec)
        receipt=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,timeout=p["familyWallSeconds"])
        if receipt["returncode"]:raise RuntimeError((dest/"worker/stderr.txt").read_text()[-500:])
        return json.loads((dest/"result.json").read_text())
    def publish(row):
        with (out/"closed.jsonl").open("a") as f:print(json.dumps(row),file=f)
    rows=shared.schedule(p["cases"],alloc["lanes"],case,publish)
    if len(rows)!=len(p["cases"]) or any(not r["ok"] for r in rows):raise RuntimeError("partial/failed recovery arm")
    saved=[];lost=[];drift=[];totals={"flat":0,"packed":0}
    for r in rows:
        a={arm["mode"]:arm["completed"] for arm in r["arms"]}
        for mode in totals:totals[mode]+=int(a[mode])
        if a["flat"]!=r["historical"]:drift.append(r["id"])
        if a["packed"] and not a["flat"]:saved.append(r["id"])
        if a["flat"] and not a["packed"]:lost.append(r["id"])
    shared.save(out/"summary.json",dict(cases=len(rows),recovered=totals,gained=saved,lost=lost,
        historicalOutcomeDifferences=drift,gate=bool(len(saved)>=2 and not lost and len(drift)<=2),
        scope="conditional first recovery under recorded clocks. Terminal strength requires prospective games."))
    

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();p=json.loads(path.read_text());out=ROOT/p["output"]
    if len(sys.argv)==3:
        dest=Path(sys.argv[2]);one(p,json.loads((dest/"spec.json").read_text()),out)
    else:
        with compute_slot(p["id"]):
            if out.exists():raise FileExistsError(out)
            try:run(path,p)
            except BaseException as err:
                if out.exists():shared.save(out/"failure.json",dict(error=repr(err)))
                raise
