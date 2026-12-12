"""Compare native-equivalent work and wall time on real private game streams."""
from contextlib import contextmanager
import gzip
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_live_forks.build import BASE
from benchmarks.v6_phase_clock.contracts import args_for, check_parity
from benchmarks.v6_deferred_histories import build

HERE = Path(__file__).resolve().parent
LOCAL = ROOT/"results/local-v6-deferred-histories-2026-11-21-v1"
ENGINE = ROOT/"reference/assets/stockfish14"
RELEASE = ROOT/"results/local-v6-paired-preference-playing-2026-11-21-v2/original"
CORPUS = ROOT/"results/sketch5-v6-phase-clock-50-2026-11-21-v1/match"
FIELDS = ("choice","strategy","positions","rootWorlds","offPathWorlds","carriedWorlds",
          "freshWorlds","infosets","pmax","iterations","expansions","stockfishCalls",
          "mixedActions","empty","reserveAttempts","reserveSuccesses")


def save(path, obj):
    with path.open("x") as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def enroll():
    roster = []
    for color in ("white","black"):
        other = "black" if color == "white" else "white"
        seen = set()
        for d in sorted(CORPUS.glob("control-*-"+other)):
            path = d/"replay.json.gz"
            game = json.loads(gzip.decompress(path.read_bytes()))
            opening = " ".join(f["move"] for f in game["frames"][1:9])
            if opening not in seen:
                seen.add(opening)
                spec = json.loads((d/"spec.json").read_bytes())
                roster.append(dict(id=d.name,color=color,opening=opening,seed=spec[color+"Seed"],
                                   path=str(path.relative_to(ROOT)),sha=sha(path)))
            if len(seen)==6: break
        assert len(seen)==6
    return roster


@contextmanager
def env(defer, audit):
    clean = {k:v for k,v in os.environ.items() if not k.startswith("FOW_")}
    if defer: clean["FOW_DEFER_HISTORIES"]="1"
    if audit: clean["FOW_TREE_HISTORY_AUDIT"]="1"
    with patch.dict(os.environ,clean,clear=True):
        yield


def qualification(binary, release, engine, parent):
    with env(False,False):
        parity=check_parity(binary,release,engine)
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",str(parent/"sources"),str(HERE/"prune.cpp"),"-o",str(parent/"prune")],check=True)
    subprocess.run([parent/"prune"],check=True)
    return dict(pruningCases=3,disabledParity=parity)


def trial(binary, spec, defer, audit, count):
    frames = json.loads(gzip.decompress((ROOT/spec["path"]).read_bytes()))["frames"]
    args = args_for(binary,ENGINE)
    args.seed, args.rounds = spec["seed"],24
    with env(defer,audit):
        worker=Worker(args,"candidate",spec["color"][0])
    rows=[]
    try:
        idx = int(spec["color"]=="black")
        for seq,ply in enumerate(range(idx,len(frames)-1,2),1):
            if seq>count: break
            private=[r[spec["color"]] for r in frames[max(0,ply-1):ply+1]]
            previous=frames[ply-1]["move"] if seq>1 else "-"
            end=time.monotonic()+170
            start=time.monotonic()
            worker.send(wire(seq,previous,"-",180.,end,private))
            row=worker.read(end)
            if row is None or row["seq"]!=seq: raise RuntimeError("native deadline or protocol")
            row["hostSeconds"]=time.monotonic()-start
            rows.append(row)
    finally:
        worker.close()
    return rows


def semantics(row):
    return {k:row.get(k) for k in FIELDS}


def run():
    LOCAL.mkdir(exist_ok=False)
    roster=enroll()
    save(LOCAL/"roster.json",roster)
    binary=build.build(BASE,LOCAL)
    save(LOCAL/"pins.json",{str(p.relative_to(ROOT)):sha(p) for p in [*BASE.iterdir(),*HERE.glob("*.py"),
        HERE/"design.md",HERE/"prune.cpp",HERE/"audit.inc",ENGINE,RELEASE,binary] if p.is_file()})
    save(LOCAL/"qualification.json",qualification(binary,RELEASE,ENGINE,LOCAL))
    pairs=[]
    for i,spec in enumerate(roster):
        folder=LOCAL/(spec["id"]+"-"+spec["color"])
        folder.mkdir()
        if i in (0,6):
            a=trial(binary,spec,False,True,6)
            b=trial(binary,spec,True,True,6)
            save(folder/"tree-audit.json",[a,b])
            assert [x["treeHistoryReceipt"] for x in a]==[x["treeHistoryReceipt"] for x in b]
        results=[]
        for repeat,flag in enumerate((False,True,True,False) if i%2==0 else (True,False,False,True)):
            rows=trial(binary,spec,flag,False,12)
            save(folder/f"run-{repeat}.json",rows)
            candidate=[semantics(row) for row in rows]
            if results and candidate!=results[0]["semantics"]: raise ValueError("Fixed-work discrepancy: "+spec["id"])
            results.append(dict(lazy=flag,semantics=candidate,seconds=sum(x.get("searchSeconds",0) for x in rows),
                                turns=len(rows),new=rows[-1].get("edgesDeferred"),used=rows[-1].get("edgesMaterialized")))
        e,l=[median(r["seconds"] for r in results if r["lazy"]==f) for f in (False,True)]
        pairs.append(dict(id=spec["id"],color=spec["color"],turns=results[0]["turns"],
                          eagerSeconds=e,lazySeconds=l,reduction=1-l/e))
        print(json.dumps(pairs[-1]),flush=True)
    colors={c:median(r["reduction"] for r in pairs if r["color"]==c) for c in ("white","black")}
    reduction=median(r["reduction"] for r in pairs)
    save(LOCAL/"summary.json",dict(cases=pairs,medianReduction=reduction,byColor=colors,
         parityTurns=sum(r["turns"] for r in pairs),repetitionsPerMode=2,auditedTrees=12,
         qualifies=reduction>=.08 and min(colors.values())>0))


if __name__=="__main__":
    with compute_slot("Lazy exact private histories on complete V6 search trees"):
        run()
