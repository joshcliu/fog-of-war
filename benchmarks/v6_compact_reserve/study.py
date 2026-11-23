"""Qualify cold storage on actual private observations at the first native overflow."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.controller import replace


def checksum(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def save(path, data):
    path.write_text(json.dumps(data,indent=2)+"\n")


def build(base,out):
    frozen=base.read_text()
    original=frozen[frozen.index("int fb_observe("):frozen.index("int fb_move(")]
    copy=replace(original,"int fb_observe(","int packed_observe(")
    copy=replace(copy,"CompatibleSample sample{","PackedSample sample{")
    copy=replace(copy,"std::vector<State> extra;","std::vector<PackedBoard> extra;")
    copy=replace(copy,"committed.push_back(entry.board);","committed.push_back(entry.key.board());")
    copy=replace(copy,"extra.push_back(entry.board);","extra.push_back(entry.key);")
    copy=replace(copy,"pool.spare_boards.swap(extra)","cold.swap(extra)")
    frozen=replace(frozen,'extern "C" {','static std::vector<State>* saved_parents=nullptr;\nextern "C" {')
    frozen=replace(frozen,"pool.states.swap(committed);pool.started=true;",
                          "pool.states.swap(committed);if(sampling && saved_parents)saved_parents->swap(committed);pool.started=true;")
    src=out/"probe.cpp"
    src.write_text(frozen+'\n#include "packed.hpp"\nstatic std::vector<PackedBoard> cold;\n'+copy+(HERE/"probe.cpp").read_text())
    shutil.copyfile(HERE/"packed.hpp",out/"packed.hpp")
    subprocess.run(["c++","-O3","-std=c++17",src,"-o",out/"probe"],check=True)


def transcript(spec):
    with gzip.open(ROOT/spec["prefix"],"rt") as f: archive=json.load(f)
    assert archive["outcome"]=={"hit":4000001}
    frames=archive["frames"]
    assert frames[-1]["ply"]==spec["ply"]
    ops=[]
    side=spec["side"]
    for i,frame in enumerate(frames):
        ops.append(frame[side])
        if i%2==(side=="black") and i+1<len(frames):ops.append("move "+frames[i+1]["move"])
    return "\n".join(ops)+"\n"


def fingerprints(file,base_rows):
    h=hashlib.sha256()
    with file.open("rb") as f:
        wanted=base_rows*93
        while wanted:
            data=f.read(min(wanted,1<<20))
            if not data:raise ValueError("short board stream")
            h.update(data);wanted-=len(data)
        prefix=h.hexdigest()
        while data:=f.read(1<<20):h.update(data)
    return dict(baseSha256=prefix,allSha256=h.hexdigest(),bytes=file.stat().st_size)


def analyze(rows,plan):
    groups=[]
    for case in plan["cases"]:
        data=[r for r in rows if r["origin"]==case["id"]]
        flat=[r for r in data if r["name"] in ("A1","A2")]
        packed=[r for r in data if r["name"] in ("B1","B2")]
        wide=next(r for r in data if r["name"]=="wide-control")
        parent=next(r for r in data if r["name"]=="parents")
        assert len({r["baseSha256"] for r in data})==1
        assert all(r["allSha256"]==wide["allSha256"] for r in packed)
        assert all(r["generated"]==wide["generated"] and r["updates"]==wide["updates"] for r in data)
        baseline=statistics.mean(r["seconds"] for r in flat)
        elapsed=statistics.mean(r["seconds"] for r in packed)
        groups.append(dict(id=case["id"],side=case["side"],ply=case["ply"],baseSeconds=baseline,
            packedSeconds=elapsed,timeRatio=elapsed/baseline,
            peakRssRatio=max(r["peakRss"] for r in packed)/max(r["peakRss"] for r in flat),
            storedRatio=packed[0]["spare"]/flat[0]["spare"],anchorByteRatio=packed[0]["anchorBytes"]/flat[0]["anchorBytes"],
            parentPayloadRatio=parent["parentAudit"]["tightPayloadBytes"]/flat[0]["anchorBytes"],
            parentScanSeconds=parent["parentAudit"]["secondPassSeconds"],
            singletonParents=parent["parentAudit"]["singletonParents"],
            referencedParents=parent["parentAudit"]["referencedParents"]))
    pooled=sum(g["packedSeconds"] for g in groups)/sum(g["baseSeconds"] for g in groups)
    return dict(exactOrderedParity=True,distinctOrigins=len(groups),cases=groups,pooledTimeRatio=pooled,
        parentGate=all(g["parentPayloadRatio"]<=.80 and g["parentScanSeconds"]<=.10*g["baseSeconds"] for g in groups),
        packedGate=bool(pooled<=1.10 and max(g["timeRatio"] for g in groups)<=1.30 and
            all(g["peakRssRatio"]<=1.05 and g["storedRatio"]>=1.75 and g["anchorByteRatio"]<=1 for g in groups)),
        interpretation="Engineering qualification for held-out Linux recovery and full-game forks only.")


def run(plan,path):
    for name,expected in plan["hashes"].items():
        if checksum(ROOT/name)!=expected:raise ValueError(f"Hash mismatch: {name}")
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    build(ROOT/plan["base"],out)
    exe=out/"probe"
    special=json.loads(subprocess.check_output([exe,"fixtures"],text=True))
    assert special["testedStates"]>=64 and special["packedBytes"]==50
    save(out/"build.json",dict(binary=checksum(exe),generatedSource=checksum(out/"probe.cpp"),
        compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0],fixtures=special))
    rows=[]
    for case in plan["cases"]:
        wire=transcript(case)
        for name in case["order"]:
            mode="parents" if name=="parents" else ("packed" if name.startswith("B") else "flat")
            width=plan["larger"] if mode=="packed" or name=="wide-control" else plan["smaller"]
            with tempfile.TemporaryDirectory() as tmp:
                raw=Path(tmp)/"canonical.bin"
                proc=subprocess.run([exe,mode,case["side"],str(case["salt"]),str(plan["cap"]),str(width),raw],
                    input=wire,text=True,capture_output=True,timeout=plan["processWallSeconds"])
                if proc.returncode:raise RuntimeError(f"{case['id']} {name}: {proc.returncode} {proc.stderr[-500:]}")
                parts=[json.loads(line) for line in proc.stdout.splitlines()]
                r=parts[-1]
                assert r["kind"]=="overflow" and r["spare"]==width
                r.update(fingerprints(raw,2*plan["smaller"]),origin=case["id"],name=name)
                assert r["bytes"]==93*(r["spare"]+r["active"])
                if mode=="parents":r["parentAudit"]=parts[0]
                with (out/"closed.jsonl").open("a") as log:print(json.dumps(r),file=log)
                rows.append(r)
                print(case["id"],name,round(r["seconds"],3),flush=True)
    summary=analyze(rows,plan)
    save(out/"summary.json",summary)
    print("parent",summary["parentGate"],"packed",summary["packedGate"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    path=parser.parse_args().plan
    plan=json.loads(path.read_text())
    with compute_slot(plan["id"]):
        out=ROOT/plan["output"]
        if out.exists():raise FileExistsError(out)
        try:run(plan,path)
        except BaseException as e:
            if out.exists():save(out/"failure.json",dict(error=repr(e)))
            raise
