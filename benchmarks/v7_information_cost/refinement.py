"""Build the native allocation experiment and replay withheld natural private histories."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.greek_gift_model import trajectory_posterior as data
from benchmarks.v7_opening_clocks import prepared_reply_study as frozen

HERE = Path(__file__).resolve().parent
DESIGN = HERE / "refinement-protocol.json"
PLAN = data.read(DESIGN)
OUT = data.ROOT / "results" / PLAN["id"]
PREVIOUS = data.ROOT / "results/local-v7-information-seed-2026-11-22-v1"
MODES = (("off", 32), ("flat", 32), ("sighting", 32), ("longReference", 96))
FIELDS = ("seq", "choice", "strategy", "positions", "iterations", "expansions", "rootWorlds", "samplerExpired")


def build():
    current = data.read(data.ROOT/"submission/selected/current.json")
    archive = data.ROOT/current["archive"]
    assert current["arenaVersion"] == 7 and data.hash_file(archive) == current["sha256"] == PLAN["base"]
    pins = data.read(frozen.OUT/"build.json")
    assert data.hash_file(frozen.ENGINE) == pins["stockfish"] and data.hash_file(frozen.OUT/"pristine") == pins["pristine"]
    src = OUT/"sources"
    src.mkdir()
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.endswith("/"):
                continue
            if name.startswith("native/"):
                (src/Path(name).name).write_bytes(z.read(name))
            if name.startswith("benchmarks/") and name.endswith(".py"):
                assert (PREVIOUS/"inference"/name).read_bytes() == z.read(name)
        assert all((frozen.MODEL/f).read_bytes() == z.read("model/"+f) for f in ("0.npz", "1.npz"))
        assert Path(frozen.player.__file__).read_bytes() == z.read("player.py")
    shutil.copy2(frozen.OUT/"pristine",OUT/"pristine")
    shutil.copy2(HERE/"refinement.inc",src/"sight.inc")
    path = src/"search.hpp"
    code = frozen.replace(path.read_text(), "    bool king_sampling=false;",
                          '    bool king_sampling=false;\n#include "sight.inc"')
    code = frozen.replace(code, "NodePtr node;bool biased=false;",
                         "NodePtr node;bool biased=false,sight_target=false,followup=false;")
    code = frozen.replace(code, "            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);",
                         """            if(sight_mode) node=sight_leaf(attempt,sight_fixed,followup);
            sight_target=bool(node);
            if(!sight_target){
            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);""")
    code = frozen.replace(code, "            if(node->terminal||node->expanding)return;\n        }\n        if(expand(node,evaluator)&&biased){",
                         """            if(node->terminal||node->expanding)return;
            }
        }
        const bool published=expand(node,evaluator);
        if(published && sight_target){
            std::lock_guard<std::mutex> guard(mutex);
            if(followup) sight_followups++; else sight_replies++;
        }
        if(published&&biased){""")
    code = frozen.replace(code, "step=0;stop=false;worker_error=nullptr;",
                         "step=0;stop=false;worker_error=nullptr;\n        if(sight_mode){sight_fixed=rounds!=0;begin_sight(sight_seed);}")
    code = frozen.replace(code, 'Metrics m;m.text("implementation","cpp");', '''Metrics m;m.text("implementation","cpp");
        if(sight_mode){
            m.set("sightMode",sight_mode);m.set("sightSlots",sight_slots);m.set("sightOffers",sight_offers);
            m.set("sightOwn",sight_followups);m.set("sightReply",sight_replies);m.set("sightSetup",sight_setup);
            m.set("sightCovered",sight_covered);m.set("sightAnchored",sight_full_prefix);
            m.set("sightCandidates",sight_mass.size());
            m.text("sightLeader",sight_mass.empty()?"-":uci(actual->actions[sight_actions[0]]));
            m.text("sightOther",sight_mass.empty()?"-":uci(actual->actions[sight_actions[1]]));
        }''')
    path.write_text(code)
    path = src/"brain.cpp"
    code = frozen.replace(path.read_text(), "        bool empty=false;", '''        std::string sight="off";
        if(role=="candidate" && std::getenv("FOGITOS_SIGHTING_SEARCH")) sight=std::getenv("FOGITOS_SIGHTING_SEARCH");
        if(sight!="sighting" && sight!="flat" && sight!="off") throw std::runtime_error("unknown sighting mode");
        bool empty=false;''')
    path.write_text(frozen.replace(code,"                        auto result=bot->search->solve",
                                  '''                        bot->search->sight_mode=sight=="sighting"?2:(sight=="flat"?1:0);
                        bot->search->sight_seed=opt.seed;
                        auto result=bot->search->solve'''))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",OUT/"probe"],check=True)
    data.save(OUT/"build.json",dict(archive=current["sha256"], binary=data.hash_file(OUT/"probe"),
                  pristine=pins["pristine"], stockfish=pins["stockfish"], runner=data.hash_file(Path(__file__)),
                  protocol=data.hash_file(DESIGN), sources={p.name:data.hash_file(p) for p in src.iterdir()}))


def enroll():
    exclude = {r["id"] for r in data.read(PREVIOUS/"roster.json")}
    strata=defaultdict(list)
    for r in data.read(data.FIELD/"match-roster.json"):
        if r["arm"]=="off" and r["id"] not in exclude:
            strata[r["opponent"],r["color"]].append(r)
    seeds=set()
    roster=[]
    for key in sorted(strata):
        accepted=0
        for r in sorted(strata[key],key=lambda x:sha256(("two-sided-refinement-v1|"+x["id"]).encode()).digest()):
            if r["seed"] in seeds:
                continue
            seeds.add(r["seed"])
            side=r["color"]
            replay=data.FIELD/"match"/r["id"]/"replay.json.gz"
            frames=data.frames_at(replay)
            stream=data.Stream(side)
            turns=[]
            for ply,frame in enumerate(frames[:-1]):
                bank=frame["clocks"][int(side=="black")]
                info=stream.observe(frame[side],bank)
                if info is None:
                    continue
                actual=frames[ply+1]["move"]
                assert actual in info["legal"]
                turns.append(dict(bank=bank,legal=info["legal"],ack=frames[ply-1]["move"] if ply>=2 else "-",
                                  views=[f[side] for f in frames[max(0,ply-1):ply+1]]))
                stream.record(actual)
                if len(turns)==12:
                    break
            dest=OUT/"cases"/r["id"]
            dest.mkdir(parents=True)
            data.save(dest/"wire.json",dict(side=side,seed=r[side+"Seed"],turns=turns))
            roster.append(dict(id=r["id"],side=side,opponent=r["opponent"],seed=r["seed"],
                               replay=data.hash_file(replay),wire=data.hash_file(dest/"wire.json")))
            accepted+=1
            if accepted==2:
                break
        assert accepted==2
    assert len(roster)==12 and len(seeds)==12
    data.save(OUT/"roster.json",roster)
    return roster


def play(gid):
    dest=OUT/"cases"/gid
    wire=data.read(dest/"wire.json")
    rows={}
    for mode,rounds in MODES:
        use=mode in ("flat","sighting")
        os.environ["FOGITOS_SIGHTING_SEARCH"]=mode if use else "off"
        args=SimpleNamespace(brain=str(OUT/("probe" if use else "pristine")),engine=str(frozen.ENGINE),
                             seed=wire["seed"],rounds=rounds)
        actor=frozen.player.Worker(args,"candidate",wire["side"][0])
        decisions=[]
        try:
            for seq,t in enumerate(wire["turns"],1):
                end=time.monotonic()+90.
                actor.send(frozen.player.wire(seq,t["ack"],"-",t["bank"],end,t["views"]))
                event=actor.read(end)
                assert event and event["seq"]==seq and not event["empty"] and event["choice"] in t["legal"]
                assert ("sightMode" in event)==use
                if use:
                    assert event["sightOwn"]+event["sightReply"]<=event["sightOffers"]<=event["sightSlots"]<=rounds//2
                    assert 0<=event["sightAnchored"]<=1.00001 and 0<=event["sightCovered"]<=1.00001
                decisions.append({k:v for k,v in event.items() if k in FIELDS or k.startswith("sight")})
        finally:
            actor.close()
        rows[mode]=decisions
    data.save(dest/"decisions.json",rows)


def grade(roster):
    games=[]
    for case in roster:
        dest=OUT/"cases"/case["id"]
        results=data.read(dest/"decisions.json")
        wire=data.read(dest/"wire.json")
        assert len(wire["turns"])==len(results["off"])
        counts=Counter()
        for off,flat,signal,ref in zip(*(results[k] for k,_ in MODES),strict=True):
            assert len({r["positions"] for r in (off,flat,signal,ref)})==1
            counts.update(turns=1,offAgree=off["choice"]==ref["choice"],flatAgree=flat["choice"]==ref["choice"],
                          signalAgree=signal["choice"]==ref["choice"],changed=flat["choice"]!=signal["choice"],
                          eligible=signal["sightCandidates"]>0,slots=signal["sightSlots"],followups=signal["sightOwn"],
                          replies=signal["sightReply"],flatFollowups=flat["sightOwn"])
        games.append(dict(**case,**counts))
    total={k:sum(g[k] for g in games) for k in counts}
    active=sum(g["followups"]>0 for g in games)
    changed=sum(g["changed"]>0 for g in games)
    passed=(total["followups"]>=12 and active>=4 and changed>=3 and
            total["signalAgree"]>=max(total["offAgree"],total["flatAgree"]))
    record=dict(games=games,totals=total,followupGames=active,changedGames=changed,passForFreshForks=passed)
    data.save(OUT/"result.json",record)
    print(json.dumps({k:v for k,v in record.items() if k!="games"}))


def main():
    OUT.mkdir()
    data.save(OUT/"protocol.json",PLAN)
    build()
    roster=enroll()
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(frozen.MODEL),
                      FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"))
    os.environ.pop("FOGITOS_SIGHTING_SEARCH",None)
    with patch.object(frozen,"OUT",OUT):
        frozen.parity()
    def worker(case):
        subprocess.run([sys.executable,"-m","benchmarks.v7_information_cost.refinement",case["id"]],check=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(worker,roster))
    grade(roster)


if __name__ == "__main__":
    if len(sys.argv)>1:
        play(sys.argv[1])
    else:
        with data.compute_slot("Qualify two-turn native private-information search"):
            main()
