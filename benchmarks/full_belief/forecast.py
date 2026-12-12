"""Forecast tactical reply opportunities from sealed private snapshots, with no referee input."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
CAPTURE_ID = "sketch5-full-belief-tactical-coverage-2026-11-18-v1"
ID = "sketch5-full-belief-tactical-forecasts-2026-11-18-v1"


def probe(package, library, snapshot, private, out):
    sys.path[:0] = [str(package),str(package/"correctness/native"),str(package/"correctness/source/src"),
                    str(package/"runtime/site-packages"),str(package/"vendor/mit-starter"),str(ROOT)]
    # Load the standalone new component without shadowing release packages.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from menus import Kernel, representatives, reference
    from referee import FowBoard
    import fow_rust
    import numpy as np
    kernel=Kernel(library)
    history=json.loads(private.read_text())
    outputs=[]
    for row in json.loads(snapshot.read_text()):
        sealed=snapshot.parent/row["pool"]
        assert hashlib.sha256(sealed.read_bytes()).hexdigest()==row["sha256"]
        with gzip.open(sealed,"rt") as src:
            fens=src.read().splitlines()
        assert len(fens)==row["size"]
        info=dict(case=snapshot.parent.name,ply=row["ply"],size=len(fens),matched=row["matchesRecordedWork"],
                  coverage=row["traceCoverage"],moves=row["moves"],originalRoots=row["liveDraw"])
        if not fens or not row["moves"]:
            outputs.append(dict(**info,status="empty pool or no legal action"))
            continue
        turn=next(t for t in history["turns"] if t["ply"]==row["ply"])
        native=fow_rust.BoundedBelief(fens,history["side"]=="white",262144,history["seed"])
        assert native.size()==len(fens)
        seed=hashlib.sha256(f"{ID}/{snapshot.parent.name}/{row['ply']}".encode()).digest()
        rng=random.Random(seed)
        start=time.perf_counter()
        indices=rng.sample(range(len(fens)),min(512,len(fens)))
        sample=native.get_by_index(indices)
        tactical=kernel.evaluate(sample,row["moves"])
        selected=representatives(tactical,min(len(sample),32),rng)
        duration=time.perf_counter()-start
        assert sample==[fens[j] for j in indices]
        all_rows=kernel.evaluate(fens,row["moves"])
        assert np.array_equal(all_rows[indices],tactical)
        audited=0
        for i in [0,*rng.sample(range(len(fens)), min(len(fens),5))]:
            flags=reference(FowBoard(fens[i]),row["moves"])
            assert flags==all_rows[i].tolist(), (snapshot.parent.name,row["ply"],fens[i])
            audited+=len(flags)
        sets={"uniform32":indices[:32],"uniform128":indices[:128],"tactical32":[indices[i] for i in selected]}
        matrices={arm:all_rows[choices] for arm,choices in sets.items()}
        matrices["full"]=all_rows
        if turn["roots"]:
            matrices["live"]=kernel.evaluate(turn["roots"],row["moves"])
        forecast={}
        for arm,values in matrices.items():
            forecast[arm]=dict(n=len(values), counts={str(bit):np.count_nonzero(values & bit, axis=0).tolist()
                                                       for bit in (1,2,4,8,16)})
        outputs.append(dict(**info,status="sealed",featuresAndNativeDrawMs=1000*duration,forecasts=forecast,
                            extractions=sets, checkedRefereeMoves=audited))
    with out.open("x") as dest:
        json.dump(outputs,dest)


def main(plan_path):
    sys.path.insert(0,str(ROOT))
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.submission_composition.study import read,save,sha
    plan=read(plan_path)
    upstream=ROOT/"results"/CAPTURE_ID
    receipt=read(upstream/"receipt.json")
    previous=read(upstream/"protocol.json")
    pins={**plan["hashes"],**plan["remoteHashes"]}
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    assert receipt["completed"]==receipt["planned"]==48 and receipt["protocol"]==sha(upstream/"protocol.json")
    package=ROOT/".build"/CAPTURE_ID
    with compute_slot(ID):
        out=ROOT/plan["output"]
        out.mkdir()
        save(out/"protocol.json",plan)
        lib=out/"menus.so"
        subprocess.run(["c++","-O3","-std=c++17","-shared","-fPIC",str(ROOT/"benchmarks/full_belief/tactics.cpp"),"-o",str(lib)],check=True)
        hw=hardware(previous["resources"],len(previous["cases"]))
        save(out/"hardware.json",hw)
        def lane_work(index,cpus):
            for case in previous["cases"][index::len(hw["lanes"])]:
                name=case["id"]+"/capture.json"
                assert sha(upstream/name)==receipt["captures"][name]
                target=out/(case["id"]+".json")
                with target.with_suffix(".log").open("x") as log:
                    subprocess.run(["taskset","-c",",".join(map(str,cpus)),str(ROOT/previous["python"]),
                                    "-I","-S","-B",str(Path(__file__).resolve()),"--probe",str(package),str(lib),
                                    str(upstream/name), str(ROOT/case["private"]),str(target)],cwd=ROOT,stdout=log,
                                   stderr=subprocess.STDOUT,check=True,timeout=600,
                                   env=dict(os.environ,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1"))
        with ThreadPoolExecutor(max_workers=len(hw["lanes"])) as pool:
            futures=[pool.submit(lane_work,i,lane) for i,lane in enumerate(hw["lanes"])]
            for future in futures:
                future.result()
        result={p.name:sha(p) for p in sorted(out.glob("case-*.json"))}
        assert len(result)==len(previous["cases"]) and all(sha(ROOT/k)==v for k,v in pins.items())
        save(out/"receipt.json",dict(protocol=sha(plan_path),results=result,binary=sha(lib),lanes=len(hw["lanes"])))


def register():
    sys.path.insert(0,str(ROOT))
    from benchmarks.submission_composition.study import save,sha
    root=ROOT/"results"/CAPTURE_ID
    names=["benchmarks/full_belief/"+n for n in ("forecast.py","menus.py","tactics.cpp","verify_kernel.py")]
    names+=["benchmarks/compute_slot.py","benchmarks/continual_search/resources.py","benchmarks/submission_composition/study.py"]
    dest=ROOT/"benchmarks/plans"/(ID+".json")
    assert not dest.exists()
    save(dest,dict(id=ID,output="results/"+ID,upstream=CAPTURE_ID,hashes={n:sha(ROOT/n) for n in names},
                   remoteHashes={str((root/n).relative_to(ROOT)):sha(root/n) for n in ("protocol.json","receipt.json")},
                   sampling="Use the parent protocol. Common nested random draw of up to 512 boards, a separate independent systematic offset. For every move record king exposure, recapture of our capturing piece, capture, direct king win and legality. All weighted probabilities in this diagnostic are equal-weight empirical means. The Linux timing includes sampling indices, reading the real native BTreeSet by index, parsing FENs, evaluating all private legal actions, grouping and selection. Use the same constant seed per position in all comparisons."))
    print(dest)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    stage=p.add_mutually_exclusive_group(required=True)
    stage.add_argument("--probe",type=Path,nargs=5)
    stage.add_argument("--plan",type=Path)
    stage.add_argument("--register",action="store_true")
    args=p.parse_args()
    if args.probe:probe(*args.probe)
    elif args.register:register()
    else:main(args.plan)
