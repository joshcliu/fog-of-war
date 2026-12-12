"""Compare spending one opening allowance across consecutive turns in full games."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from unittest.mock import patch

from benchmarks.v7_opening_clocks import branch_preparation as prior
from benchmarks.obscuro_transfer.study import audit_frames

base = prior.base
DESIGN = Path(__file__).with_name("branch_playing_protocol.json")
PLAN = base.read(DESIGN)
OUT = base.ROOT / "results" / PLAN["id"]
SRC = base.ROOT / "results" / PLAN["qualification"]
ADAPTIVE = base.ROOT / "results/arena-openings-v1"


def build():
    pins = base.read(SRC / "build.json")
    selected = base.read(base.ROOT / "submission/selected/current.json")
    assert base.read(SRC / "result.json")["advance"] and pins["archive"] == selected["sha256"]
    for name, h in pins["sources"].items():
        assert base.hash_file(SRC / "sources" / name) == h
    assert base.hash_file(SRC / "pristine") == pins["pristine"] and base.hash_file(base.ENGINE) == pins["stockfish"]
    for n, h in pins["model"].items():
        assert base.hash_file(base.MODEL / n) == h
    archival = base.read(ADAPTIVE / "snapshot.json")["files"]
    for name in ("reference/assets/obscuro", "reference/assets/stockfish14"):
        assert base.hash_file(ADAPTIVE / name) == archival[name]
    src = OUT / "sources"
    shutil.copytree(SRC / "sources", src)
    shutil.copy2(SRC / "pristine", OUT / "pristine")
    target = src / "brain.cpp"
    code = base.replace(target.read_text(), 'if(setting!="off" && setting!="on")',
                        'double credit=0.;size_t credit_at=0;std::string credit_move;\n        if(setting!="off" && setting!="split" && setting!="late")')
    code = base.replace(code,'bot->search->prepare_enabled=setting=="on" && !prefix && !rounds;',
                        '''const bool active=setting!="off" && !prefix && !rounds;
                        bot->search->prepare_enabled=active && setting=="split";
                        bot->search->next_credit=active && seq==credit_at && actual==credit_move?credit:0.;''')
    code = base.replace(code, "                        if(tree.prepare_enabled){", '''                        if(active){
                            m.set("followingRequest",tree.next_credit);
                            m.set("followingUse",tree.spent_credit);
                            m.set("followingHeadroom",tree.credit_headroom);
                            m.set("followingBaseLoop",tree.credit_base_loop);''')
    code = base.replace(code, '''                                tree.prepared_seq=seq;
                                tree.prepare_branches(bot->history,result.first,m,deadline);''',
                        '''                                credit_at=seq+1;
                                credit_move=choice;
                                const auto previous=now();
                                if(tree.prepare_enabled){
                                    tree.prepared_seq=seq;
                                    tree.prepare_branches(bot->history,result.first,m,deadline);
                                }
                                double spent=tree.prepare_enabled?now()-previous:0.;
                                credit=std::max(0.,.60-spent);
                                m.set("openingDeposit",credit);
                                m.set("openingSpend",spent);''')
    target.write_text(code)
    target = src / "search.hpp"
    code = base.replace(target.read_text(),'#include "branch_preparation.inc"',
                        'double next_credit=0.,spent_credit=0.,credit_headroom=0.,credit_base_loop=0.;\n#include "branch_preparation.inc"')
    code = base.replace(code,'        double loop_end=', '''        credit_base_loop=seconds;
        credit_headroom=deadline-constructed;
        spent_credit=std::min(next_credit,std::max(0.,credit_headroom-1.1*seconds-.25));
        seconds+=spent_credit/1.1;
        double loop_end=''')
    target.write_text(code)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(src/"brain.cpp"), "-o", str(OUT/"probe")], check=True)
    base.save(OUT/"build.json",dict(binary=base.hash_file(OUT/"probe"), qualified=base.hash_file(SRC/"result.json"),
              parent=base.hash_file(SRC/"build.json"), sources={p.name:base.hash_file(p) for p in src.iterdir()},
              protocol=base.hash_file(DESIGN), runner=base.hash_file(Path(__file__)),
              supervisor=base.hash_file(Path(base.player.__file__)), starter=base.hash_file(base.ROOT/"vendor/mit-starter/baseline.py"),
              adaptive=archival["reference/assets/obscuro"], adaptiveEngine=archival["reference/assets/stockfish14"],
              packagedInference={str(p.relative_to(SRC/"inference")):base.hash_file(p) for p in (SRC/"inference").rglob("*.py")}))


def actor(mode, seed, dest):
    if mode == "adaptive":
        assets = ADAPTIVE / "reference/assets"
        return [str(assets/"obscuro"), "--mode", "research", "--worlds", "256", "--capacity", "1000000",
                "--retained-worlds", "4096", "--seconds", "1", "--seed", str(seed), "--engine", str(assets/"stockfish14"),
                "--metrics", str(dest)]
    if mode in ("v7","capture"):
        return prior.bot(mode, seed, dest)
    return ["env", "FOGITOS_BRANCH_PREPARATION="+mode, sys.executable, str(Path(base.player.__file__)),
            "--brain", str(OUT/"probe"), "--role", "candidate", "--engine", str(base.ENGINE),
            "--seed", str(seed), "--metrics", str(dest)]


def audit(replay, trace, arm, side):
    audit_frames(replay, 800)
    turns = prior.clocks(replay, side)
    prior.clocks(replay, "white" if side=="black" else "black")
    assert abs(len(turns)-len(trace))<=1 or replay.get("failedSide")
    offered = {}
    used = hits = prepared = 0.
    receipts = []
    for turn,(clock,row) in enumerate(zip(turns, trace),1):
        assert row["decision"]==turn and row["move"]==clock["move"] and abs(row["bank"]-clock["bank"])<.0001
        normal = row["decisionSource"]=="search"
        assert ("followingRequest" in row)==(arm!="off" and normal)
        if arm=="off" or not normal:
            continue
        request = row["followingRequest"]
        assert abs(request-offered.get(turn-1,0.))<.0001
        available = max(0.,row["followingHeadroom"]-1.1*row["followingBaseLoop"]-.25)
        assert abs(row["followingUse"]-min(available, request))<.0001
        assert row["preparedUsed"] <= row["rootWorlds"] and (not row["preparedUsed"] or row["preparedFrom"]==turn-1)
        assert arm=="split" or row["preparedUsed"]==0
        used+=row["followingUse"]
        hits+=row["preparedUsed"]
        if "openingDeposit" in row:
            assert turn in (2,4,6,8) and clock["bank"]>=90 and not request
            spend=row["openingSpend"]
            assert 0<=spend<=clock["elapsed"]+.001 and abs(row["openingDeposit"]-max(0,.60-spend))<.0001
            assert (arm=="split")==("preparedAction" in row)
            if arm=="split":
                assert row["preparedAction"]==clock["move"] and abs(row["preparedSeconds"]-spend)<.02
            else:
                assert spend==0
            offered[turn]=row["openingDeposit"]
            prepared+=spend
        if "openingDeposit" in row or request or row["preparedUsed"]:
            receipts.append(dict(turn=turn,deposit=offered.get(turn),request=request,used=row["followingUse"],
                                 rootHits=row["preparedUsed"],elapsed=clock["elapsed"]))
    return dict(prepared=prepared, following=used, rootHits=int(hits), credits=len(offered),
                unspentFollowing=sum(offered.values())-used, receipts=receipts, missingFinal=len(turns)-len(trace))


def game(spec):
    seed, side, opp, arm = spec
    gid = f"{opp}-{seed}-{side}-{arm}"
    dest = OUT/"games"/gid
    dest.mkdir(parents=True)
    low = (seed%2==0)==(side=="white")
    cmds=[actor(arm,seed if low else seed+1000000,dest/"focal.jsonl"),
          actor(opp,seed+1000000 if low else seed,dest/"opponent.jsonl")]
    names=[arm,opp]
    if side=="black":
        cmds.reverse()
        names.reverse()
    base.save(dest/"commands.json",cmds)
    replay=prior.referee.run_match(*cmds,base=180,increment=2,max_plies=800,match_id=gid,white_name=names[0],black_name=names[1])
    with gzip.open(dest/"replay.json.gz","xt") as out:
        json.dump(replay,out)
    file=dest/"focal.jsonl"
    trace=[json.loads(line) for line in file.read_text().splitlines()] if file.is_file() else []
    status=audit(replay,trace,arm,side)
    points={"1/2-1/2":.5,"1-0":float(side=="white"),"0-1":float(side=="black")}[replay["result"]]
    result=dict(id=gid,seed=seed,color=side,opponent=opp,arm=arm,points=points,forfeit=replay.get("failedSide"),
                reason=replay["reason"],plies=len(replay["frames"])-1,**status)
    base.save(dest/"audit.json",result)
    return result


def main():
    OUT.mkdir(exist_ok=False)
    shutil.copyfile(DESIGN,OUT/"protocol.json")
    build()
    os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(base.MODEL),
                      FOW_PRIOR_SCRIPT=str(SRC/"inference/benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_PYTHON=sys.executable,FOGITOS_BRANCH_PREPARATION="off",
                      OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    with patch.object(base,"OUT",OUT):
        base.parity()
    roster=[(PLAN["firstSeed"]+100*i+j,s,o,a) for i,o in enumerate(PLAN["opponents"]) for j in range(2)
            for s in base.SIDE for a in PLAN["arms"]]
    random.Random(2473651).shuffle(roster)
    assert len(set(roster))==36
    base.save(OUT/"roster.json",roster)
    rows=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        live={pool.submit(game,spec):spec for spec in roster}
        try:
            for finished in as_completed(live):
                row=finished.result()
                rows.append(row)
                with (OUT/"closed.jsonl").open("a") as f:
                    print(json.dumps({k:v for k,v in row.items() if k!="receipts"}),file=f)
                print(row["id"],row["points"],flush=True)
        except BaseException as e:
            for f in live:
                f.cancel()
            base.save(OUT/"failure.json",dict(error=repr(e),spec=live.get(finished),closed=len(rows)))
            raise
    table=defaultdict(dict)
    for o in PLAN["opponents"]:
        for a in PLAN["arms"]:
            group=[r for r in rows if r["arm"]==a and r["opponent"]==o]
            assert len(group)==4
            table[o][a]={k:sum(r[k] for r in group) for k in ("points","credits","following","prepared","rootHits")}
    scores={a:sum(r["points"] for r in rows if r["arm"]==a) for a in PLAN["arms"]}
    failures=[r["id"] for r in rows if r["forfeit"]]
    exposure=all(t["split"]["rootHits"] and t["split"]["following"]>0 and t["late"]["following"]>0 for t in table.values())
    advance=not failures and exposure and scores["split"]>=max(scores.values()) and scores["split"]>min(scores.values())
    base.save(OUT/"result.json",dict(games=len(rows),points=scores,opponents=table,forfeits=failures,advance=advance))


if __name__=="__main__":
    with base.compute_slot(PLAN["id"]):
        main()
