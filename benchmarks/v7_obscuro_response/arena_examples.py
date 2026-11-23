"""Retrospective application of the two frozen predictors to the published queen offers."""
import json
from pathlib import Path
import subprocess
import tempfile
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.v7_hidden_reply.build import ROOT,MOBILITY,PREDICTOR,HERE as THREAT
from benchmarks.v7_obscuro_response.study import HERE,predict
from benchmarks.v7_hidden_mobility.endings import grade

def run():
    arena=ROOT/"results/arena-greek-v34-mobility-2026-11-22"
    params=json.loads((HERE/"models.json").read_bytes())
    results=[]
    with tempfile.TemporaryDirectory() as d:
        src=MOBILITY/"sources";tmp=Path(d);exe=tmp/"probe"
        core=(src/"brain.cpp").read_text().split("int main(",1)[0]
        core+='\nnamespace obscuro {\n#include "private_reply.hpp"\n#include "reply.hpp"\n}\n'
        (tmp/"probe.cpp").write_text(core+(HERE/"probe.inc").read_text())
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",src,"-I",PREDICTOR.parent,"-I",THREAT,
                        "-I",HERE,tmp/"probe.cpp","-o",exe],check=True)
        for game_id in json.loads((arena/"summary.json").read_bytes())["losses"]:
            g=json.loads((arena/(game_id+".json")).read_bytes())
            moves=[f["move"] for f in g["frames"][1:]]
            audit=grade(g,g["white"]=="Greek Gift")
            lines=subprocess.run([exe],input=" ".join(moves)+"\n",capture_output=True,text=True,check=True).stdout.splitlines()
            decision=next((line.split() for line in lines[:-1] if int(line.split()[0])==len(moves)-1),None)
            r=dict(game=game_id,offer=moves[-2],reply=moves[-1],escape=audit["alternativesSurvivingNextPly"],
                   attackers=audit["actualAttackers"],visibleAttackers=audit["visibleBoardAttackers"])
            if decision:
                x=np.array([list(map(float,decision[2:]))])
                assert decision[1]=="1" and r["escape"]
                r.update(generic=float(1/(1+np.exp(-x[0,0]))),
                         baselineCalibrated=float(predict(x[:,:1],params["baseline"])[0]),
                         specialist=float(predict(x,params["obscuro"])[0]))
            else:assert not r["escape"]
            results.append(r)
    print(json.dumps(results,indent=2))
if __name__=="__main__":
    with compute_slot("v7-obscuro-response-arena-examples"):
        run()
