"""Verify the opt-in controller, rebuildable library and isolated Linux v5 entry point."""
import json
import os
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import Bot, FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.symbolic_history.build import build
from benchmarks.symbolic_history.check_rules import run as special_moves


def qualify(plan):
    assert os.uname().nodename=="sketch5.csail.mit.edu"
    out=ROOT/plan["output"]
    expected={**plan["hashes"],**plan["remoteHashes"]}
    with compute_slot(plan["id"]):
        for name, checksum in expected.items():assert sha(ROOT/name)==checksum,name
        out.mkdir(exist_ok=False)
        save(out/"pins.json",expected)
        save(out/"protocol.json",plan)
        save(out/"allocation.json",dict(cpus=sorted(os.sched_getaffinity(0)),gpus=0,load=os.getloadavg()))
        try:
            dest=ROOT/plan["build"]
            build(dest,ROOT/plan["archive"])
            p=read(dest/"package-manifest.json")
            for k,meta in p["files"].items():assert sha(dest/k)==meta["sha256"],k
            assert p["symbolicLibraryPlatform"]==["Linux","x86_64"]
            save(out/"package-manifest.json",p)
            rare=special_moves(dest/"correctness/symbolic/domains.so")
            assert rare["checkedActions"]==1646 and rare["perspectives"]==16
            save(out/"special-moves.json",rare)
            python=ROOT/plan["nativePython"]
            checks={}
            for name in ("frozen","off","plain","sight","history"):
                payload=ROOT/plan["payload"] if name=="frozen" else dest
                result=out/(name+"-controller.json")
                mode="off" if name=="frozen" else name
                command=[python,"-I","-B",Path(__file__).with_name("check_controller.py"),payload,
                         payload/"correctness/native",payload/"runtime/stockfish",result,mode]
                # Apply the process-local startup policy already used by the v5 release.
                subprocess.run([python,ROOT/"benchmarks/misty_thp/launch.py","--mode","off","--",*command],
                               check=True,timeout=35)
                checks[name]=read(result)
            assert checks["frozen"]==checks["off"]
            assert all(row["searched"]==checks["frozen"]["searched"] for row in checks.values())
            wires=[]
            for mode in ("off","history"):
                metrics=out/(mode+"-wire.jsonl")
                command=["env","PATH="+str(python.parent)+":"+os.environ["PATH"],"FOGITOS_SYMBOLIC_STANDBY="+mode,
                         str(dest/"run.sh"),"--seed",str(plan["wireSeed"]),"--metrics",str(metrics)]
                bot=Bot(command,True,180,2)
                try:
                    board=FowBoard()
                    bot.observe(observation(board,True),0)
                    move,elapsed=bot.move(180.)
                    assert move in {m.uci() for m in fow_moves(board)}
                finally:bot.close()
                row,=map(json.loads,metrics.read_text().splitlines())
                launch=read(metrics.with_suffix(".launch.json"))
                assert launch["symbolicMode"]==mode and launch["isolated"] and not launch["globalSitePackages"]
                assert row["move"]==move and row["source"] in ("book","search","search_checkpoint")
                assert not row["error"] and elapsed < row["budgetSeconds"]+.35 and not bot.failure
                assert (row.get("symbolicStandby",{}).get("used") is False) if mode=="history" else "symbolicStandby" not in row
                wires.append(dict(mode=mode,move=move,source=row["source"],elapsed=elapsed))
            save(out/"review.json",dict(passed=True,wire=wires,fixed=checks,rareActions=rare["checkedActions"],
                                        library=sha(dest/"correctness/symbolic/domains.so"),strengthGames=0))
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)));raise

if __name__=="__main__":qualify(read(sys.argv[1]))
