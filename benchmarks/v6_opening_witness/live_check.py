"""Fixed-work local mechanism check. Each ranking sees the same completed native tree."""
from contextlib import ExitStack
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.overflow_fork.family import Game
from benchmarks.v6_live_forks import build, family
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_opening_witness.qualify import qualified_source

def run(path):
    plan=json.loads(path.read_text())
    out=ROOT/plan["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    import hashlib
    for name,h in plan["hashes"].items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h,name
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        build.build(work)
        src=work/"sources"
        shutil.copyfile(HERE/"witness.hpp",src/"witness.hpp")
        (src/"paired.hpp").write_text(replace(qualified_source(),"namespace lab {","namespace anchored {"))
        brain=src/"brain.cpp"
        code=replace(brain.read_text(),'#include "ranking.hpp"','#include "ranking.hpp"\n#include "witness.hpp"\n#include "paired.hpp"')
        code=replace(code,'m.set("teacherSeconds",now()-start);','''m.set("teacherSeconds",now()-start);
                            Metrics corrected;
                            anchored::rank_pair(*bot,result.first,corrected,deadline);
                            m.fields["anchored"]=corrected.json();''')
        brain.write_text(code)
        subprocess.run(["c++","-std=c++17","-O3","-pthread",brain,"-o",work/"paired"],check=True)
        results=[]
        for seed in plan["seeds"]:
            with ExitStack() as scope:
                game=Game();seats=[]
                for i in (0,1):
                    args=SimpleNamespace(brain=str(work/"paired"),engine=str(ROOT/"reference/assets/stockfish14"),
                        role="candidate",rounds=4,seed=seed+1000000*i,metrics=None,laboratory=False)
                    s=family.Seat(family.CONTROL,args,("w","b")[i]);scope.callback(s.close);seats.append(s)
                for ply in range(plan["plies"]):
                    if family.end(game):break
                    seats[game.seat].extend()
                    row,fail=family.decide(game,seats)
                    assert not fail and row["teacherStatus"]==row["anchored"]["teacherStatus"]=="complete"
                    baseline,anchored=row["teacherKnownMass"],row["anchored"]["teacherKnownMass"]
                    assert anchored>=baseline-1e-10
                    if ply==1:assert baseline==0 and abs(anchored-1)<1e-9
                    results.append(dict(seed=seed,ply=ply,roots=row["rootWorlds"],old=baseline,new=anchored,
                        oldCovered=row["teacherCovered"],newCovered=row["anchored"]["teacherCovered"],
                        native=row["move"],oldChoice=row["teacherChoice"],newChoice=row["anchored"]["teacherChoice"]))
                    assert not family.commit(game,row)
        (out/"rows.json").write_text(json.dumps(results,indent=2)+"\n")
        black=[r for r in results if r["ply"]%2]
        summary=dict(turns=len(results),blackTurns=len(black),blackGained=sum(r["new"]>r["old"]+1e-10 for r in black),
            blackGainedBothActions=sum(r["newCovered"]>r["oldCovered"]+1e-10 for r in black),
            newDisagreements=sum(r["newChoice"]!=r["oldChoice"] for r in results))
        (out/"summary.json").write_text(json.dumps(summary)+"\n");print(summary)
if __name__=="__main__":
    with compute_slot("Short local private-trail availability check"):run(Path(sys.argv[1]))
