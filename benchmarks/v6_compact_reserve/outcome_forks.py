"""Fork both seats immediately before a historical contradiction and play to a result."""
from collections import Counter
from contextlib import ExitStack, nullcontext
import copy
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock import study as shared
from benchmarks.v6_compact_reserve import build_siblings
from benchmarks.v6_forced_pairs.family import lab
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.controller import ChildWorker, replace
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_search_allocation import local_clone_cleanup


def build(plan, out):
    build_siblings.build(ROOT/plan["base"],out)
    src=out/"sources"
    snap=(ROOT/"benchmarks/v6_live_forks/snapshot.hpp").read_text()
    a=snap.index("    DIR* dir=");b=snap.index("    if(agent)for",a)
    snap=snap[:a]+'    if(!allocation_lab::single_thread())throw std::runtime_error("snapshot not quiescent");\n'+snap[b:]
    snap=replace(snap,"            boards(a->spare->anchor.states);","""            boards(a->spare->anchor.states);
            uint64_t hash=1469598103934665603ULL;
            for(const auto& key:a->spare->anchor.cold) hash=(hash^Hash{}(key.board()))*1099511628211ULL;
            out<<' '<<a->spare->anchor.cold.size()<<' '<<hash;
            auto cursor_rng=a->spare->cursor.rng;
            out<<' '<<a->spare->cursor.index<<' '<<a->spare->cursor.stride<<' '<<cursor_rng();""")
    (src/"snapshot.hpp").write_text(snap)
    shutil.copyfile(ROOT/"benchmarks/v6_search_allocation/midturn.hpp",src/"midturn.hpp")
    path=src/"brain.cpp";s=replace(path.read_text(),"int main(",'#include "midturn.hpp"\n#include "snapshot.hpp"\nint main(')
    # Historical own actions remain known even when the historical opponent design differed.
    s=replace(s,'if(empty || choice=="-")throw std::runtime_error("prefix failed");\n                    bot->record_move(parse_move(forced));choice=forced;',
              '''if(empty){
                        bot->spare->record(true,forced);
                        bot->history=bot->recall.append(bot->history,"a:"+forced);
                        ++bot->own_moves;
                    }else bot->record_move(parse_move(forced));
                    choice=forced;''')
    s=replace(s,"            size_t seq,count;",'''            if(line.rfind("LABSNAP ",0)==0){lab::snapshot(line.substr(8),bot.get(),fallback,empty);continue;}
            if(line.rfind("LABBRANCH ",0)==0){
                std::istringstream input(line.substr(10)); uint64_t seed; int enabled;
                if(!(input>>seed>>enabled)||(enabled!=0 && enabled!=1))throw std::runtime_error("bad research mode");
                RNG streams(seed);fallback.rng.seed(streams());
                if(bot){bot->rng.seed(streams());bot->spare->sibling_mode=bool(enabled);}
                std::cout<<"{\\"seed\\":"<<seed<<",\\"enabled\\":"<<enabled<<"}"<<std::endl;continue;
            }
            size_t seq,count;''')
    path.write_text(s)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",path,"-o",out/"fork-brain"],check=True)
    shared.save(out/"build.json",{name:shared.sha(out/name) for name in ("brain","fork-brain","probe")})


def prefix(case,frames,seats):
    game=live.Game()
    target=2*(case["decision"]-1)+int(case["side"]=="black")
    for ply in range(target):
        assert live.end(game) is None
        frame=frames[ply]
        game.clocks=list(frame["clocks"])
        for i,color in enumerate(("white","black")):
            view=live.referee.observation(game.board,i==0)
            assert view==frame[color]
            game.pending[i].append(view)
        side=game.seat
        forward=frames[ply+1]["move"]
        row=seats[side].move(["prefix "+forward,*game.pending[side]],game.clocks[side])
        game.pending[side]=[]
        assert row["decisionSource"]=="prefix" and row["move"]==forward
        assert live.commit(game,row) is None
        game.frames[-1]=frames[ply+1].copy()
    game.clocks=list(frames[target]["clocks"])
    assert abs(game.clocks[game.seat]-case["bank"])<.00001
    assert all(seat.context is not None for seat in seats)
    return game


def family(plan,spec,dest):
    case=spec["case"]
    d=(ROOT/case["receipt"]).parent
    with gzip.open(d/"replay.json.gz","rt") as f:frames=json.load(f)["frames"]
    side=int(case["side"]=="black")
    fixed=spec["stage"]=="contract"
    rows=[]; signatures=None
    with ExitStack() as stack:
        seats=[]
        for i in (0,1):
            args=SimpleNamespace(brain=str(ROOT/plan["output"]/"fork-brain"),engine=str(ROOT/plan["stockfish"]),
                role="candidate",seed=case["nativeSeed"] if i==side else spec["opponentSeed"],rounds=12 if fixed else 0,
                laboratory=True,metrics=None)
            env={"FOGITOS_PACKED_RESERVE":str(int(i==side)),"FOGITOS_RESERVE_SIBLINGS":"0"}
            with patch.dict(os.environ,env):
                seat=live.Seat(live.CONTROL,args,("w","b")[i]);stack.callback(seat.close)
            seats.append(seat)
        origin=prefix(case,frames,seats)
        live.log_game(dest,"origin",origin,dict(result="*",reason="matched recovery boundary"))
        for index,mode in enumerate(spec["arms"]):
            with ExitStack() as branch:
                copies,sign=live.clone(seats,branch)
                if signatures is None:signatures=sign
                assert sign==signatures
                for i,seat in enumerate(copies):
                    for j,worker in enumerate(seat.workers):
                        seed=spec["futureSeed"]+2*i+j
                        flag=int(i==side and j==0 and mode=="siblings")
                        assert lab(worker,f"LABBRANCH {seed} {flag}")==dict(seed=seed,enabled=flag)
                game=copy.deepcopy(origin)
                cut=len(game.trace)
                result=live.play(game,copies,cut+4 if fixed else 800)
                if result is None:
                    assert fixed
                    result=dict(result="*",reason="fixed-work horizon",failedSide=None)
                tag=f"{index}-{mode}"
                live.log_game(dest,tag,game,result)
                if result["result"]!="*":audit_frames(dict(frames=game.frames,**result),800)
                after=game.trace[cut:]
                focal=after[::2]
                rows.append(dict(mode=mode,outcome=result,accepted=len(after),endClocks=game.clocks,
                    sources=dict(Counter(r["decisionSource"] for r in focal)),
                    first=focal[0] if focal else None,
                    fixedTrace=[[r.get(k) for k in ("move","positions","iterations","rootWorlds","strategy")] for r in after] if fixed else None))
    if fixed:
        assert len(rows)==2 and rows[0]["fixedTrace"]==rows[1]["fixedTrace"] and len(rows[0]["fixedTrace"])==4
    return dict(spec=spec["id"],case=case["id"],side=side,arms=rows,originSignatures=signatures)


def run(path,plan):
    for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/name)!=pin:raise ValueError("Changed input "+name)
    out=ROOT/plan["output"];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    try:
        build(plan,out)
        remote=plan["machine"]=="Sketch5"
        if remote:
            resources=shared.hardware(plan["resources"],len(plan["games"]))
            shared.save(out/"allocation.json",resources);shared.bounded.LANES=resources["lanes"]
        for stage in ("contract","terminal"):
            specs=[s for s in plan["games"] if s["stage"]==stage]
            def one(spec,lane=None):
                dest=out/spec["id"];dest.mkdir(exist_ok=False)
                shared.save(dest/"spec.json",spec)
                if remote:
                    receipt=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,timeout=plan["familyWallSeconds"])
                    if receipt["returncode"]:raise RuntimeError((dest/"worker/stderr.txt").read_text()[-600:])
                else:
                    shared.save(dest/"result.json",family(plan,spec,dest))
                return json.loads((dest/"result.json").read_text())
            def publish(record):
                with (out/"closed.jsonl").open("a") as f:print(json.dumps(record),file=f)
                print("closed",record["spec"],flush=True)
            if remote:records=shared.schedule(specs,resources["lanes"],one,publish)
            else:
                records=[]
                for s in specs:
                    row=one(s);publish(row);records.append(row)
            if stage=="contract":shared.save(out/"contract.json",dict(passed=True,registered=len(records)))
            else:
                totals=Counter();failures=[];delta=Counter()
                for r in records:
                    for arm in r["arms"]:
                        val=points(arm["outcome"],r["side"])
                        totals[arm["mode"]]+=val
                        delta[r["case"]]+=val*(1 if arm["mode"]=="siblings" else -1)
                        if arm["outcome"]["failedSide"]:failures.append(dict(family=r["spec"],arm=arm["mode"],**arm["outcome"]))
                shared.save(out/"summary.json",dict(points=dict(totals),pairs=len(records),byOrigin=dict(delta),forfeits=failures,
                    independentFullGamesEligible=remote and len(records)==52 and totals["siblings"]-totals["ordinary"]>=4 and
                    sum(v>0 for v in delta.values())>=3 and not any(
                    a["outcome"]["failedSide"]==("white","black")[r["side"]] for r in records for a in r["arms"] if a["mode"]=="siblings")))
    except BaseException as error:
        shared.save(out/"failure.json",dict(error=repr(error)))
        raise


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();plan=json.loads(path.read_text())
    local=patch.object(ChildWorker,"close",local_clone_cleanup.close) if sys.platform=="darwin" else nullcontext()
    with local:
        if len(sys.argv)==3:
            dest=Path(sys.argv[2]);shared.save(dest/"result.json",family(plan,json.loads((dest/"spec.json").read_text()),dest))
        else:
            with compute_slot(plan["id"]):run(path,plan)
