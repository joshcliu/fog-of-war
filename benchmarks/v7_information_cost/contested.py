"""Test a two-sided exchange extension on moves that defend or retreat a contested piece."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.v7_information_cost import queen_memory as queen
from benchmarks.v7_information_cost import queen_tree
from benchmarks.v7_information_cost import reply_value as previous

base = queen.base
data = previous.data
HERE = Path(__file__).resolve().parent
PLAN = base.read(HERE / "contested-protocol.json")
OUT = base.ROOT / "results" / PLAN["id"]
REFERENCE = base.OUT / "pristine"


def build():
    release = base.read(base.ROOT / "submission/selected/current.json")
    archive = base.ROOT / release["archive"]
    pins = base.read(base.OUT / "build.json")
    assert release["sha256"] == PLAN["base"] == base.hash_file(archive)
    assert base.hash_file(REFERENCE) == pins["pristine"] and base.hash_file(base.ENGINE) == pins["stockfish"]
    source = OUT / "source"
    source.mkdir()
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                (source / Path(name).name).write_bytes(z.read(name))
            if name.startswith("benchmarks/") and name.endswith(".py"):
                assert (queen.refinement.PREVIOUS / "inference" / name).read_bytes() == z.read(name)
        assert Path(base.player.__file__).read_bytes() == z.read("player.py")
        assert all((base.MODEL / n).read_bytes() == z.read("model/" + n) for n in pins["models"])
    shutil.copyfile(HERE / "contested.inc", source / "contested.inc")
    search = source / "search.hpp"
    code = search.read_text()
    for before, after in [
        ("    bool king_sampling=false;", '    bool king_sampling=false;\n#include "contested.inc"'),
        ("        int completed=0;", "        if(contested_on)begin_contested(rounds!=0,loop_end);\n        int completed=0;"),
        ("NodePtr node;bool biased=false;", "NodePtr node;bool biased=false;int contested_kind=0;"),
        ("            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);", """            if(contested_on)node=contested_target(attempt,contested_kind);
            if(!node){
            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);"""),
        ("            if(node->terminal||node->expanding)return;\n        }\n        if(expand(node,evaluator)&&biased){",
         """            if(node->terminal||node->expanding)return;
            }
        }
        const bool published=expand(node,evaluator);
        if(published && contested_kind){
            std::lock_guard<std::mutex> guard(mutex);
            if(contested_kind==1)++contested_defenses;
            else if(contested_kind==2)++contested_recaptures;
            else ++contested_retreats;
        }
        if(published && biased){"""),
        ('Metrics m;m.text("implementation","cpp");', '''Metrics m;m.text("implementation","cpp");
        if(contested_on){
            m.set("defenses",contested_defenses);m.set("recaptures",contested_recaptures);
            m.set("retreats",contested_retreats);m.set("contestedLines",contested_lines.size());
            m.flag("contestedExpired",contested_expired);m.set("contestedSetup",contested_setup);
        }''' + '\n        if(std::getenv("FOGITOS_DIAG_QUEEN_TREE")){' + queen_tree.DIAGNOSTIC + '}')
    ]:
        code = base.replace(code, before, after)
    search.write_text(code)
    brain = source / "brain.cpp"
    marker = "                        auto result=bot->search->solve"
    brain.write_text(base.replace(brain.read_text(), marker,
                     '''                        bot->search->contested_on=role=="candidate" && std::getenv("FOGITOS_CONTESTED") && std::string(std::getenv("FOGITOS_CONTESTED"))=="1";
''' + marker))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",source/"brain.cpp","-o",OUT/"probe"],check=True)
    shutil.copy2(REFERENCE, OUT / "pristine")
    base.save(OUT/"build.json",dict(archive=release["sha256"],probe=base.hash_file(OUT/"probe"),
              frozen=pins, runner=base.hash_file(Path(__file__)), protocol=base.hash_file(HERE/"contested-protocol.json"),
              sources={p.name:base.hash_file(p) for p in source.iterdir()}))


def decisions(binary, side, seed, frames, diagnose=False):
    stream = data.Stream(side)
    args = SimpleNamespace(brain=str(binary), engine=str(base.ENGINE), seed=seed, rounds=24)
    actor = base.player.Worker(args, "candidate", side[0])
    rows = []
    try:
        for ply,frame in enumerate(frames[:-1]):
            bank = frame["clocks"][int(side=="black")]
            private = stream.observe(frame[side],bank)
            if private is None:
                continue
            ack = frames[ply-1]["move"] if ply>=2 else "-"
            end = time.monotonic()+90
            views = [f[side] for f in frames[max(0,ply-1):ply+1]]
            actor.send(base.player.wire(len(rows)+1,ack,"-",bank,end,views))
            e = actor.read(end)
            assert e and e["seq"]==len(rows)+1 and (e["choice"] in private["legal"] or e["choice"]=="-")
            fields = ("positions","seq","choice","strategy","iterations","rootWorlds","empty","defenses",
                      "recaptures","retreats","contestedLines","contestedExpired","contestedSetup","samplerExpired")
            if diagnose:
                fields += queen.ACTIONS
            rows.append(dict(ply=ply, **{k:e[k] for k in fields if k in e}))
            played = frames[ply+1]["move"]
            assert played in private["legal"]
            stream.record(played)
            if len(rows)==16:
                break
    finally:
        actor.close()
    return rows


def development():
    os.environ["FOGITOS_DIAG_QUEEN_TREE"]="1"
    rows=[]
    for h in range(2):
        for seed in queen.SEEDS:
            old=queen.OUT/f"{seed}-{h}-d1e2"
            frames=data.frames_at(old/"continuation.json.gz")[:10]
            row=decisions(OUT/"probe","white",seed,frames,True)[-1]
            assert row["ply"]==8
            rows.append(dict(history=h,seed=seed,**row))
    del os.environ["FOGITOS_DIAG_QUEEN_TREE"]
    base.save(OUT/"development.json",rows)


def roster():
    used={r["sourceSeed"] for r in base.read(previous.OUT/"roster.json")}
    groups=defaultdict(list)
    for r in base.read(previous.FIELD/"match-roster.json"):
        if r["arm"]=="ordinary":
            groups[r["color"],r["opponent"]].append(r)
    selected=[]
    for key,items in sorted(groups.items()):
        n=0
        for r in sorted(items,key=lambda row:sha256(("contested-square-2|"+row["id"]).encode()).digest()):
            if r["seed"] in used:
                continue
            used.add(r["seed"])
            replay=previous.FIELD/"match"/r["id"]/"replay.json.gz"
            i=len(selected)
            selected.append(dict(index=i,id=r["id"],side=r["color"],opponent=r["opponent"],
                seed=2695233000+i,sourceSeed=r["seed"],replay=str(replay.relative_to(base.ROOT)),sha256=base.hash_file(replay)))
            n+=1
            if n==4:break
        assert n==4
    assert len(selected)==24
    base.save(OUT/"roster.json",selected)
    return selected


def inspect(case):
    frames=data.frames_at(base.ROOT/case["replay"])
    rows={}
    for arm,binary in (("ordinary",REFERENCE),("contested",OUT/"probe")):
        rows[arm]=decisions(binary,case["side"],case["seed"],frames)
    tally=Counter()
    first=None
    for a,b in zip(rows["ordinary"],rows["contested"],strict=True):
        assert a["ply"]==b["ply"] and a["positions"]==b["positions"]
        valid=a["choice"]!="-" and b["choice"]!="-"
        changed=valid and a["choice"]!=b["choice"]
        tally.update(turns=1, abstain=not valid,changed=changed,lines=b.get("contestedLines",0)>0,
                     recaptureTurns=b.get("recaptures",0)>0,recaptures=b.get("recaptures",0),
                     samplerTimeout=bool(a.get("samplerExpired") or b.get("samplerExpired")),
                     analysisTimeout=bool(b.get("contestedExpired")))
        if changed and b.get("recaptures",0)>0 and first is None:
            first=dict(ply=a["ply"],native=a["choice"],expert=b["choice"])
    dest=OUT/"cases"/case["id"]
    dest.mkdir(parents=True)
    base.save(dest/"decisions.json",rows)
    return dict(**case,tally=dict(tally),first=first)


def terminal(case):
    assert base.hash_file(base.ROOT/case["replay"])==case["sha256"]
    frames=data.frames_at(base.ROOT/case["replay"])
    # Initialize the referee storage at exactly the original clocks/position.
    # Only each seat's private views and own accepted moves go to its two workers.
    chosen=case["first"]
    ply=chosen["ply"]
    returns={}
    receipts=[]
    for key in ("native","expert"):
        first=chosen[key]
        request=dict(side=case["side"],ply=ply,prefix=frames[:ply+1],native=first,expert=chosen["expert" if key=="native" else "native"],
                     futureSeeds=[2695234000+case["index"]],postDecisionClocks=frames[ply+1]["clocks"])
        with ExitStack() as scope:
            g,seats,receipt=queen.replay_private_prefix({"stockfish":str(base.ENGINE)},request,REFERENCE,24,scope)
            receipts.append(receipt)
            assert queen.live.commit(g,{"move":first}) is None
            outcome=queen.live.play(g,seats,800)
            assert outcome is not None
            dest=OUT/"cases"/case["id"]
            queen.live.log_game(dest,key,g,outcome)
            queen.audit_frames(dict(frames=g.frames,**outcome),800)
            returns[key]=dict(outcome=outcome,points=.5 if outcome["result"]=="1/2-1/2" else
                              float((outcome["result"]=="1-0")==(case["side"]=="white")))
    assert receipts[0]==receipts[1]
    record=dict(id=case["id"],sourceStyle=case["opponent"],side=case["side"],ply=ply,arms=returns)
    base.save(dest/"terminal.json",record)
    return record


def main():
    with base.compute_slot(PLAN["id"]):
        OUT.mkdir()
        base.save(OUT/"protocol.json",PLAN)
        cases=roster()
        build()
        os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(base.MODEL),
                          FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(queen.refinement.PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"),
                          OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
        os.environ.pop("FOGITOS_CONTESTED",None)
        os.environ.pop("FOGITOS_DIAG_QUEEN_TREE",None)
        with patch.object(base,"OUT",OUT):
            base.parity()
        os.environ["FOGITOS_CONTESTED"]="1"
        development()
        with ThreadPoolExecutor(max_workers=3) as pool:
            reviewed=list(pool.map(inspect,cases))
        totals=sum((Counter(c["tally"]) for c in reviewed),Counter())
        valid=[c for c in reviewed if c["first"]]
        base.save(OUT/"diagnostic.json",dict(totals=dict(totals),cases=reviewed,eligible=len(valid)))
        games=[]
        if len(valid)>=4 and len({c["opponent"] for c in valid})>=2:
            with ThreadPoolExecutor(max_workers=2) as pool:
                games=list(pool.map(terminal,valid[:12]))
        points={arm:sum(g["arms"][arm]["points"] for g in games) for arm in ("native","expert")}
        styles={g["sourceStyle"] for g in games if g["arms"]["expert"]["points"]>g["arms"]["native"]["points"]}
        failures=sum(bool(r["outcome"].get("failedSide")) for g in games for r in g["arms"].values())
        base.save(OUT/"result.json",dict(totals=dict(totals),eligible=len(valid),paired=len(games),points=points,
            forfeits=failures,qualified=not failures and points["expert"]-points["native"]>=2 and len(styles)>=2,pairs=games))
        print(dict(totals),len(valid),points,flush=True)


if __name__=="__main__":
    main()
