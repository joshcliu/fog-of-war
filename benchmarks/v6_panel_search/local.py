"""Play both ways of committing two independent search policies against released V6."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker,wire
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_phase_clock import contracts
from benchmarks.v6_panel_search.build import build,BASE

HERE=Path(__file__).resolve().parent
DEST=ROOT/"results/local-v6-panel-consensus-2026-11-21-v1"
ORIGINAL=ROOT/"results/local-v6-paired-preference-playing-2026-11-21-v2/original"
ENGINE=ROOT/"reference/assets/stockfish14"
PLAYER=ROOT/"benchmarks/v5_deadline_reserve/player.py"
SIDES=("white","black")

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def save(path,data):
    with path.open("x") as stream:
        json.dump(data,stream,indent=2)
        stream.write("\n")

def flags():
    return {k:v for k,v in os.environ.items() if not k.startswith("FOW_")}

def qualify():
    brain=DEST/"brain"
    with patch.dict(os.environ,flags(),clear=True):
        parity=contracts.check_parity(brain,ORIGINAL,ENGINE)
    cases=[]
    for side in (True,False):
        args=contracts.args_for(brain,ENGINE)
        args.rounds=8
        with patch.dict(os.environ,{**flags(),"FOW_PANEL_SEARCH":"consensus","FOW_PANEL_AUDIT":"1"},clear=True):
            w=Worker(args,"candidate","w" if side else "b")
        differs=events=0
        try:
            previous=None
            for seq,(actual,frames,legal) in enumerate(contracts.history(side),1):
                if seq>5: break
                if previous:
                    differs+=int(actual!=previous["panelPrimary"] or actual!=previous["panelSecondary"])
                events+=len(frames)+int(actual!="-")
                end=time.monotonic()+120
                w.send(wire(seq,actual,"-",180,end,frames))
                row=w.read(end)
                assert row["panelAuditedEvents"]==events and row["choice"] in legal
                assert row["iterations"]==row["panelSecondaryIterations"]==9
                left,right=row["panelLeftValues"],row["panelRightValues"]
                assert set(left)==set(right)==legal
                expected=row["panelPrimary"]
                if row["panelDisagreed"] and row["panelComparable"]:
                    regret={m:max(max(left.values())-left[m],max(right.values())-right[m]) for m in legal}
                    expected=min(legal,key=lambda m:(regret[m],m!=row["panelPrimary"],m))
                assert row["choice"]==expected
                previous=row
        finally:
            w.close()
        assert differs>0
        cases.append(dict(white=side,consumedActualDifferent=differs,events=events))
    return dict(disabledParity=parity,privateFeedback=cases)

def game(spec):
    mode,seed,color=spec
    d=DEST/f"{mode}-{seed}-{color}"
    d.mkdir(exist_ok=False)
    cmds=[]
    for side in SIDES:
        focal=side==color
        seat_seed=seed if (side=="white")== (seed%2==0) else seed+1000000
        cmd=["env","-u","FOW_PANEL_SEARCH","-u","FOW_PANEL_AUDIT"]
        if focal:cmd.append("FOW_PANEL_SEARCH="+mode)
        cmd.extend([sys.executable,"-Bu",str(PLAYER),"--brain",str(DEST/"brain" if focal else ORIGINAL),
                    "--engine",str(ENGINE),"--seed",str(seat_seed),"--rounds","8","--metrics",str(d/(side+".jsonl"))])
        cmds.append(cmd)
    save(d/"fixture.json",dict(mode=mode,color=color,seed=seed,commands=cmds))
    start=time.monotonic()
    replay=referee.run_match(*cmds,base=180,increment=2,match_id=d.name)
    with gzip.open(d/"replay.json.gz","xt") as f: json.dump(replay,f,separators=(",",":"))
    audit_replay(replay,[180,2])
    rows=[json.loads(line) for line in (d/(color+".jsonl")).read_text().splitlines()]
    committed=replay["frames"][1+SIDES.index(color)::2]
    assert len(rows)>=len(committed)
    for row,frame in zip(rows,committed):
        assert row["move"]==frame["move"]
        if row.get("panelPrimary","-")!="-":
            if mode=="primary":assert row["move"]==row["panelPrimary"]
            elif row.get("panelDisagreed") and row.get("panelComparable"):
                assert row["move"]==row["panelCompromise"]
    scored=rows[:len(committed)]
    failed=replay.get("failedSide")
    pts={"1-0":float(color=="white"),"0-1":float(color=="black"),"1/2-1/2":.5}[replay["result"]]
    out=dict(id=d.name,mode=mode,seed=seed,color=color,points=pts,failed=failed,reason=replay["reason"],
             plies=len(replay["frames"])-1,seconds=time.monotonic()-start,
             disagreements=sum(r.get("panelDisagreed",False) for r in scored),
             switches=sum(r.get("panelPrimary","-") not in ("-",r["move"]) for r in scored),
             sources=dict(Counter(r["decisionSource"] for r in scored)),replayHash=digest(d/"replay.json.gz"))
    save(d/"score.json",out)
    print(json.dumps(out),flush=True)
    return out

def main():
    DEST.mkdir(exist_ok=False)
    build(DEST)
    pins={str(p.relative_to(ROOT)):digest(p) for p in [*BASE.iterdir(),HERE/"design.md",HERE/"build.py",HERE/"panels.hpp",
         Path(__file__),PLAYER,ENGINE,ORIGINAL,DEST/"brain",*sorted((DEST/"sources").iterdir())] if p.is_file()}
    save(DEST/"pins.json",pins)
    oracle=DEST/"oracle.cpp"
    oracle.write_text('#include "belief.cpp"\n#include "adaptive.hpp"\n#include "panels.hpp"\n'
                      'int main(){using obscuro::common_action;return !('
                      'common_action({1.,.8,-1.},{-1.,.7,1.},0)==1 && '
                      'common_action({1.,0.},{0.,1.},1)==1 && '
                      'common_action({1.,1.,-1.},{1.,1.,1.},2)==0);}\n')
    subprocess.run(["c++","-std=c++17","-pthread","-I",str(DEST/"sources"),oracle,"-o",DEST/"oracle"],check=True)
    subprocess.run([DEST/"oracle"],check=True)
    save(DEST/"qualification.json",qualify())
    specs=[(mode,seed,c) for seed in range(2144918001,2144918005) for c in SIDES
           for mode in (("primary","consensus") if seed%2 else ("consensus","primary"))]
    save(DEST/"roster.json",specs)
    completed=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(0,len(specs),2):
            pair=list(pool.map(game,specs[i:i+2]))
            completed.extend(pair)
            if any(r["failed"] for r in pair):
                save(DEST/"stop.json",dict(reason="forfeit during engineering screen",games=completed))
                return
    byarm={}
    for mode in ("primary","consensus"):
        games=[r for r in completed if r["mode"]==mode]
        byarm[mode]=dict(points=sum(r["points"] for r in games),games=len(games),forfeits=sum(bool(r["failed"]) for r in games),
                         changedByColor={c:sum(r["switches"] for r in games if r["color"]==c) for c in SIDES},
                         disagreementByColor={c:sum(r["disagreements"] for r in games if r["color"]==c) for c in SIDES})
    p,c=byarm["primary"],byarm["consensus"]
    passed=(c["points"]>=5 and c["points"]>p["points"] and min(c["disagreementByColor"].values())>0)
    save(DEST/"summary.json",dict(arms=byarm,qualified=passed,scope="local fixed work"))
    print(byarm,flush=True)

if __name__=="__main__":
    with compute_slot("Two carried independent v6 searches local full-game engineering screen"):
        main()

