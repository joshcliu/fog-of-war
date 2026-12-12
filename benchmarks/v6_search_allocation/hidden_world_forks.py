"""Value three search allocations over every hidden world of one identical private history."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
import json
import shlex
import shutil
import subprocess
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_search_allocation.boundary_probe import digest

ARMS=("native","leader","challenger")


def build(plan,out):
    src=out/"sources";shutil.copytree(ROOT/plan["adapter"]/"sources",src)
    h=src/"search.hpp";code=h.read_text()
    code=replace(code,"Vec predictions;Metrics audit_rows;", "std::string private_prefix;Vec predictions;Metrics audit_rows;")
    code=replace(code,"const double resumed=parked_at;", "private_prefix=lab_tree_digest();\n            const double resumed=parked_at;")
    code=replace(code,'m.fields["predictedPointGains"]', 'm.text("studyPrefixDigest",private_prefix);m.text("studyFinalDigest",lab_tree_digest());m.fields["predictedPointGains"]')
    h.write_text(code)
    main=src/"brain.cpp";code=main.read_text()
    code=replace(code,"selector.enabled=selector.loaded && !prefix;","selector.enabled=selector.loaded && !prefix && bot->own_moves==3;\n                        if(selector.enabled)rounds=32;")
    main.write_text(code)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",main,"-o",out/"actor"],check=True)
    for arm in ARMS:
        model=ROOT/plan["adapter"]/(("shadow" if arm=="native" else arm)+".txt")
        path=out/(arm+".sh")
        path.write_text("#!/bin/sh\nunset FOW_RESEARCH_ALLOCATION_AUDIT\nexport FOW_RESEARCH_ALLOCATION_MODEL="+shlex.quote(str(model))+"\nexec "+shlex.quote(str(out/"actor"))+' "$@"\n')
        path.chmod(0o700)


def world_set(prefix, known_reply):
    board=live.referee.FowBoard()
    for text in prefix:board.push(board.parse_uci(text))
    assert not board.turn
    sample=board.copy();sample.push(sample.parse_uci(known_reply))
    target=live.referee.observation(sample,True)
    options=[]
    for move in live.referee.fow_moves(board):
        end=board.copy();end.push(move)
        if live.referee.outcome(end,{live.referee.position_key(end):1}) is None and live.referee.observation(end,True)==target:
            options.append(move.uci())
    return sorted(options)


def game(plan,out,s):
    dest=out/s["id"];dest.mkdir()
    g=live.Game()
    prefix=plan["prefix"]+[s["hidden"]]
    with ExitStack() as scope:
        seats=[]
        for i,binary in enumerate((out/(s["arm"]+".sh"),ROOT/plan["native"])):
            args=SimpleNamespace(brain=binary,role="candidate",seed=s["seed"]+1000000*i,
                                 engine=ROOT/plan["engine"],rounds=8,laboratory=True,metrics=None)
            seat=live.Seat(live.CONTROL,args,("w","b")[i]);scope.callback(seat.close);seats.append(seat)
        for move in prefix:
            side=g.seat
            assert seats[side].gen.send("prefix "+move) is None
            row,failed=live.decide(g,seats);assert not failed and row["move"]==move and row["decisionSource"]=="prefix"
            # Designated historical prefix. All hidden worlds expose exactly the same predecision clock.
            g.clocks[side]=178.
            assert live.commit(g,row) is None
        assert g.clocks==[180.,180.] and g.seat==0
        row,failed=live.decide(g,seats);assert not failed
        assert row["decisionSource"]=="search" and row["positions"]==len(plan["worlds"])
        assert row["allocationMode"]==s["arm"]
        wire=g.wire_input[0].copy()
        assert live.commit(g,row) is None
        result=live.play(g,seats)
    assert result
    live.log_game(dest,"game",g,result)
    audit_frames(dict(frames=g.frames,**result),800)
    assert sum("allocationMode" in t for t in g.trace)==1
    record=dict(**s,points=points(result,0),
                plies=len(g.trace),outcome=result,whiteWire=wire,action=row["move"],target=row["targetMove"],
                prefixDigest=row["studyPrefixDigest"],endDigest=row["studyFinalDigest"],expansions=row["targetCompleted"],
                immediatelyLost=len(g.trace)==len(prefix)+1 and result["result"]=="0-1")
    (dest/"score.json").write_text(json.dumps(record)+"\n")
    return record


def grade(plan,rows):
    worlds=plan["worlds"];seeds=plan["seeds"]
    lookup={(r["seed"],r["hidden"],r["arm"]):r for r in rows}
    assert len(lookup)==len(rows)==len(seeds)*len(worlds)*len(ARMS)
    matrix=np.zeros((len(seeds),len(worlds),len(ARMS)))
    actions={}
    for i,seed in enumerate(seeds):
        cohort=[r for r in rows if r["seed"]==seed]
        assert len({json.dumps(r["whiteWire"]) for r in cohort})==1 and len({r["prefixDigest"] for r in cohort})==1
        actions[seed]={}
        for j,arm in enumerate(ARMS):
            records=[lookup[seed,h,arm] for h in worlds]
            assert len({r["endDigest"] for r in records})==len({r["action"] for r in records})==1
            assert all(r["expansions"]==0 if arm=="native" else r["expansions"]>0 for r in records)
            actions[seed][arm]=records[0]["action"]
            matrix[i,:,j]=[r["points"] for r in records]
    # Each fold chooses on other complete seeds. An oracle can condition on a hidden
    # queen square. A private scheduler can only choose one rule across these worlds.
    oracle=[];common=[]
    for i,test in enumerate(matrix):
        train=np.delete(matrix,i,0)
        per_world=np.argmax(train.mean(axis=0),axis=1)
        single=np.argmax(train.mean(axis=(0,1)))
        oracle.append(float(test[np.arange(len(worlds)),per_world].mean()))
        common.append(float(test[:,single].mean()))
    prior=json.loads((ROOT/plan["prior"]).read_text())
    counts={w:sum(r["move"]==w for r in prior["moves"]) for w in worlds}
    assert sum(counts.values())==12
    return dict(arms=list(ARMS),whitePoints=dict(zip(ARMS,matrix.sum(axis=(0,1)).tolist())),
                gamesPerArm=len(worlds)*len(seeds),actions=actions,
                totalForfeits=sum(bool(r["outcome"]["failedSide"]) for r in rows),
                immediateWhiteLosses={a:sum(r["immediatelyLost"] for r in rows if r["arm"]==a) for a in ARMS},
                perHiddenWorld={w:matrix[:,i,:].sum(axis=0).tolist() for i,w in enumerate(worlds)},
                equalWorldFraction=matrix.mean(axis=(0,1)).tolist(),
                descriptivePublicPriorFraction=np.average(matrix.mean(axis=0),axis=0,weights=[counts[w] for w in worlds]).tolist(),
                publicPriorCounts=counts,privateBestRuleCrossfit=common,privilegedRuleCrossfit=oracle,
                pairedHiddenOracleDelta=float(np.mean(oracle)-np.mean(common)),
                verifiedInputs="All eight worlds shared the exact White observation/clock wire and pre-slice native fingerprint per seed. End digest and action matched across worlds within allocation.",
                scope="One known opening at fixed search work and synthetic prefix clocks. Equal-world results and twelve-game public prior are sensitivity analyses only.")


def run(path):
    plan=json.loads(path.read_text());out=ROOT/plan["output"]
    for file,h in plan["pins"].items():assert digest(ROOT/file)==h,file
    assert world_set(plan["prefix"],"d5a5")==plan["worlds"]
    out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    try:
        build(plan,out)
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(lambda s:game(plan,out,s),plan["games"]))
        result=grade(plan,rows);result.update(binarySha256=digest(out/"actor"))
        (out/"summary.json").write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result),flush=True)
    except BaseException as e:
        (out/"failure.json").write_text(json.dumps(dict(error=repr(e)))+"\n")
        raise


if __name__=="__main__":
    with compute_slot("Search allocations across observationally identical hidden worlds"):
        run(Path(sys.argv[1]).resolve())
