"""Compare playable cost-aware v7 decisions with measured counterfactual belief updates."""
from collections import Counter, defaultdict
from contextlib import closing
import ctypes
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v7_information_cost import contested, expensive_pairs as price, queen_location
from benchmarks.v7_information_cost import expert_work

base = contested.base
HERE = Path(__file__).resolve().parent
PLAN = base.read(HERE / "clock-cost-choice-protocol.json")
OUT = base.ROOT / "results" / PLAN["id"]
FIELD = base.ROOT / "results/sketch5-v7-behavioral-entry-field-2026-11-22-v1"


def build():
    release = base.read(base.ROOT / "submission/selected/current.json")
    archive = base.ROOT / release["archive"]
    pins = base.read(base.OUT / "build.json")
    assert base.hash_file(archive) == PLAN["base"] == release["sha256"]
    assert base.hash_file(contested.REFERENCE) == pins["pristine"]
    assert base.hash_file(base.ENGINE) == pins["stockfish"]
    src = OUT / "sources"
    src.mkdir()
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                (src / Path(name).name).write_bytes(z.read(name))
            if name.startswith("benchmarks/") and name.endswith(".py"):
                assert (contested.queen.refinement.PREVIOUS/"inference"/name).read_bytes() == z.read(name)
        for name, digest in pins["models"].items():
            assert base.hash_file(base.MODEL/name)==digest and (base.MODEL/name).read_bytes()==z.read("model/"+name)
    shutil.copy2(HERE/"clock_cost.inc", src/"clock_cost.inc")
    header=src/"search.hpp"
    code=base.replace(header.read_text(),"    bool king_sampling=false;",'    bool king_sampling=false;\n#include "clock_cost.inc"')
    code=base.replace(code,"double loop_end=std::min(constructed+seconds,deadline),half=constructed+seconds/2;", """
        const bool forecast = cost_choice_enabled && !belief.overflow_updates && belief.states.size() >= 58364;
        const double allowance = (!rounds && forecast) ? std::min(.010, std::max(0., seconds-.001)) : 0.;
        double loop_end=std::min(constructed+seconds-allowance,deadline),half=constructed+seconds/2;
        std::vector<Vec> cost_passes;
        int next_checkpoint=1;""")
    code=base.replace(code,"completed++;record_support();", """completed++;record_support();
                    if(forecast && next_checkpoint<=3) {
                        const double progress = rounds ? double(completed)/rounds
                            : (now()-constructed)/std::max(.001,loop_end-constructed);
                        if (progress>=.25*next_checkpoint) {
                            cost_passes.push_back(actual->utilities);
                            next_checkpoint++;
                        }
                    }""")
    marker='Metrics m;m.text("implementation","cpp");'
    code=base.replace(code,marker,marker+"""
        if(forecast) {
            const double start_estimate=now();
            const double end=rounds ? hard_deadline : std::min(hard_deadline,start_estimate+allowance);
            auto chosen=choose_with_work(belief,cost_passes,choice,end,m);
            m.set("workForecastMs",1000*(now()-start_estimate));
            if(chosen!=choice){choice=chosen;played.assign(played.size(),0.);played[choice]=1.;}
        }""")
    header.write_text(code)
    brain=src/"brain.cpp"
    marker="                        auto result=bot->search->solve"
    brain.write_text(base.replace(brain.read_text(),marker,'''
                        const char* mode=std::getenv("FOGITOS_COST_CHOICE");
                        bot->search->cost_choice_enabled=!prefix && role=="candidate" && mode &&
                            std::string(mode)=="on" && bot->spare && !bot->spare->successes;
'''+marker))
    subprocess.run(["c++","-std=c++17","-O3","-pthread",brain,"-o",OUT/"brain"],check=True)
    audit=(src/"belief.cpp").read_text()+'''
extern "C" uint64_t possible_replies(void* handle) {
    uint64_t total=0;
    for(const auto& s:static_cast<Pool*>(handle)->states)
        moves(s,s.turn,[&](Move){++total;});
    return total;
}
extern "C" int verify_pair(void* handle,const char* ordinary,const char* changed,uint64_t* counts) {
    for(const auto& s:static_cast<Pool*>(handle)->states) {
        State after[2]; bool found[2]={false,false};
        moves(s,s.turn,[&](Move m){
            const std::string action=uci(m);
            int i=action==ordinary?0:action==changed?1:-1;
            if(i>=0){found[i]=true;after[i]=::apply(s,m);}
        });
        if(!found[0]||!found[1])return 1;
        counts[0]++;
        counts[1]+=survived(after[0],s.turn)&&!survived(after[1],s.turn);
        for(int i=0;i<2;i++){
            const char* u=i?changed:ordinary;
            const int to=(u[3]-'1')*8+u[2]-'a';
            counts[2+i]+=bool(visible(after[i],!s.turn)&bit(to));
        }
    }
    return 0;
}
'''
    (src/"audit.cpp").write_text(audit)
    subprocess.run(["c++","-O3","-std=c++17","-shared","-fPIC",src/"audit.cpp","-o",OUT/"audit.so"],check=True)
    base.save(OUT/"build.json",dict(release=PLAN["base"],reference=pins["pristine"],stockfish=pins["stockfish"],
              models=pins["models"],binary=base.hash_file(OUT/"brain"),audit=base.hash_file(OUT/"audit.so"),
              sources={p.name:base.hash_file(p) for p in src.iterdir()},runner=base.hash_file(Path(__file__)),
              protocol=base.hash_file(HERE/"clock-cost-choice-protocol.json")))


def frames_of(spec):
    p=base.ROOT/spec["path"]
    assert base.hash_file(p)==spec["hash"]
    with (gzip.open(p,"rt") if p.suffix==".gz" else p.open()) as f:
        return json.load(f)["frames"]


def private_turns(binary, side, seed, frames, until):
    seat=int(side=="black")
    engine=base.player.Worker(SimpleNamespace(brain=str(binary),engine=str(base.ENGINE),seed=seed,rounds=24),"candidate",side[0])
    try:
        for ply in range(seat,min(len(frames)-1,2*until),2):
            bank=frames[ply]["clocks"][seat]
            end=time.monotonic()+90
            own=frames[ply-1]["move"] if ply>=2 else "-"
            views=[f[side] for f in frames[max(0,ply-1):ply+1]]
            engine.send(base.player.wire(ply//2+1,own,"-",bank,end,views))
            row=engine.read(end)
            if not row or row["seq"]!=ply//2+1:
                raise RuntimeError("Missing or out-of-order private reply")
            yield ply,row
    finally:
        engine.close()


def sources():
    groups=defaultdict(list)
    for r in base.read(FIELD/"match-roster.json"):
        if r["arm"]!="off":continue
        dest=FIELD/"match"/r["id"]
        p=dest/"replay.json.gz"
        groups[r["opponent"],r["color"]].append(dict(id=r["id"],path=str(p.relative_to(base.ROOT)),hash=base.hash_file(p),linux=True))
    refs={r["id"]:r for r in base.read(queen_location.CACHE)["games"]}
    for g in base.read(queen_location.CACHE.with_name("selection.json")):
        greek="white" if g["white"]=="Greek Gift" else "black"
        if g["id"] not in refs or g[greek+"Version"]!=29:continue
        ref=refs[g["id"]]
        for side in ("white","black"):
            groups["Greek Gift" if side==greek else "arena opponents",side].append(dict(
                id=g["id"],path=ref["path"],hash=ref["sha256"],linux=False))
    return groups


def eligible(row):
    return row.get("positions",0)>=58364 and not row.get("empty") and row.get("overflowUpdates")==0 and not row.get("reserveSuccesses")


def enrollment(groups):
    seen=set(); picked=[]; checks=[]
    for j,((panel,side),entries) in enumerate(sorted(groups.items())):
        def order(g):
            return sha256(f"clock-cost-choice-v1|{panel}/{side}|{g['id']}".encode()).digest()
        items=sorted(entries,key=order)
        taken=0
        for i,spec in enumerate(items if items[0]["linux"] else items[:12]):
            if spec["id"] in seen:continue
            seed=2695300000+100*j+i; limit=20
            detail=dict(panel=panel,side=side,id=spec["id"])
            checks.append(detail)
            if spec["linux"]:
                path=base.ROOT/spec["path"]
                with gzip.open(path.with_name(side+".jsonl.gz"),"rt") as f:
                    eligible_logs=[row for row in map(json.loads,f) if row["decision"]<=20 and row["decisionSource"]=="search" and eligible(row)]
                if not eligible_logs:
                    detail["reason"]="no exact expensive turn";continue
                limit=eligible_logs[0]["decision"]
            found=False
            with closing(private_turns(OUT/"brain",side,seed,frames_of(spec),limit)) as stream:
                for ply,row in stream:
                    if not eligible(row):continue
                    if spec["linux"]:
                        assert ply//2+1==limit and row["positions"]==eligible_logs[0]["positions"]
                    if not row.get("ordinaryMove") or row.get("choice")=="-":
                        detail["reason"]="no completed search";break
                    pick=dict(**spec,panel=panel,side=side,seed=seed,ply=ply,positions=row["positions"],
                              native=row["ordinaryMove"],choice=row["choice"],alternatives=row.get("workAlternatives",0),
                              minGain=row.get("workMinGain"),forecastMs=row.get("workForecastMs"),expired=row.get("workExpired",False))
                    picked.append(pick);seen.add(spec["id"]);taken+=1;found=True;break
            if not found:detail.setdefault("reason","no exact expensive turn")
            else:detail["reason"]="enrolled"
            if taken==3:break
        print(panel,side,taken,flush=True)
    base.save(OUT/"sealed.json",dict(cases=picked,considered=checks))
    return picked


def audit(case):
    frames=frames_of(case);side=case["side"];ply=case["ply"]
    change=case["native"]!=case["choice"]
    row=dict(id=case["id"],panel=case["panel"],side=side,changed=change,
             historical=frames[ply+1]["move"],ordinary=case["native"],choice=case["choice"])
    if not change:return row
    original=dict(side=side,positions=case["positions"],ply=ply,actions=[case["native"],case["choice"]])
    with closing(expert_work.pool_from_private(original,frames,OUT/"audit.so")) as pool:
        count=(ctypes.c_uint64*4)()
        fn=pool.lib.verify_pair
        fn.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p,ctypes.POINTER(ctypes.c_uint64)]
        fn.restype=ctypes.c_int
        assert fn(pool.handle,case["native"].encode(),case["choice"].encode(),count)==0 and count[0]==case["positions"]
        # Price both policy choices independently of the move actually recorded.
        board=price.referee.FowBoard()
        visits=Counter([price.referee.position_key(board)])
        for frame in frames[1:ply+1]:
            board.push(board.parse_uci(frame["move"]));visits[price.referee.position_key(board)]+=1
        works=[];risk=[]
        for action in original["actions"]:
            m=board.parse_uci(action);board.push(m)
            key=price.referee.position_key(board);visits[key]+=1
            end=price.referee.outcome(board,visits)
            risk.append(bool(board.is_attacked_by(board.turn,board.king(not board.turn))))
            if end:works.append(None)
            else:
                with closing(pool.clone()) as after:
                    after.record_move(m);after.observe(price.referee.observation(board,side=="white"))
                    cnt=after.lib.possible_replies
                    cnt.argtypes=[ctypes.c_void_p];cnt.restype=ctypes.c_uint64
                    works.append(cnt(after.handle))
            visits[key]-=1;board.pop()
        row.update(work=works,newRisk=count[1]/count[0],newHistoricalRisk=not risk[0] and risk[1],
                   visibilityChange=(int(count[3])-int(count[2]))/count[0],
                   saving=1.-works[1]/works[0] if all(works) else -1.)
    return row


def run():
    with base.compute_slot(PLAN["id"]):
        OUT.mkdir()
        base.save(OUT/"protocol.json",PLAN)
        build()
        os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
                          FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(contested.queen.refinement.PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"),
                          OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",FOGITOS_COST_CHOICE="off")
        groups=sources()
        parity=[]
        for side in ("white","black"):
            fs=frames_of(groups["v7",side][0])
            for binpath in (contested.REFERENCE,OUT/"brain"):
                with closing(private_turns(binpath,side,2695299500,fs,5)) as stream:
                    rows=[(ply,{k:r.get(k) for k in ("choice","strategy","positions","iterations","rootWorlds","expansions")}) for ply,r in stream]
                parity.append(rows)
            assert parity[-2]==parity[-1]
        base.save(OUT/"parity.json",parity)
        os.environ["FOGITOS_COST_CHOICE"]="on"
        cases=enrollment(groups)
        results=[audit(c) for c in cases]
        changed=[r for r in results if r["changed"]]
        n=len(changed)
        gain=sum(r["saving"] for r in changed)/n if n else None
        passed=(n>=4 and len({r["panel"] for r in changed})>=2 and sum(r["saving"]>0 for r in changed)>n/2 and
                gain>=.20 and all(not r["newHistoricalRisk"] and r["newRisk"]<=.005 and r["visibilityChange"]<=.05 and
                                 None not in r["work"] for r in changed))
        summary=dict(enrolled=len(cases),switches=n,meanSaving=gain,passed=passed,rows=results,
                     panels=dict(Counter(r["panel"] for r in changed)),sealedSha256=base.hash_file(OUT/"sealed.json"))
        base.save(OUT/"result.json",summary)
        print({k:v for k,v in summary.items() if k!="rows"},flush=True)


if __name__=="__main__":
    run()
