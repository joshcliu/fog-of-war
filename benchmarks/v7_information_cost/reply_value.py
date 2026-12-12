"""Grade a decision-conditioned native refinement rule on private game histories."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.v7_information_cost import refinement as old

data, frozen = old.data, old.frozen
HERE = Path(__file__).resolve().parent
DESIGN = HERE / "reply-value-protocol.json"
PLAN = data.read(DESIGN)
OUT = data.ROOT / "results" / PLAN["id"]
FIELD = data.ROOT / "results/sketch5-v7-opening-credit-field-2026-11-22-v1"
MODES = (("ordinary",32),("flat",32),("informed",32),("long",96))


def build():
    release = data.read(data.ROOT/"submission/selected/current.json")
    archive = data.ROOT/release["archive"]
    assert release["arenaVersion"] == 7 and data.hash_file(archive) == release["sha256"] == PLAN["base"]
    pins = data.read(frozen.OUT/"build.json")
    assert data.hash_file(frozen.ENGINE) == pins["stockfish"]
    assert data.hash_file(frozen.OUT/"pristine") == pins["pristine"]
    src = OUT/"sources"
    src.mkdir()
    with ZipFile(archive) as z:
        for entry in z.namelist():
            if entry.startswith("native/") and not entry.endswith("/"):
                (src/Path(entry).name).write_bytes(z.read(entry))
            if entry.startswith("benchmarks/") and entry.endswith(".py"):
                assert (old.PREVIOUS/"inference"/entry).read_bytes() == z.read(entry)
        for name in ("0.npz","1.npz"):
            assert (frozen.MODEL/name).read_bytes() == z.read("model/"+name)
        assert Path(frozen.player.__file__).read_bytes() == z.read("player.py")
    shutil.copy2(frozen.OUT/"pristine",OUT/"pristine")
    shutil.copy2(HERE/"reply_value.inc",src/"reply_value.inc")
    path = src/"search.hpp"
    code = path.read_text()
    changes = [
        ("    double value=0.;\n    bool terminal", "    double value=0.,reply_initial_value=0.;\n    bool terminal"),
        ("            std::lock_guard<std::mutex> guard(mutex);\n            Identity id", """
            for (auto& child : children) child->reply_initial_value=child->value;
            std::lock_guard<std::mutex> guard(mutex);
            Identity id"""),
        ("    bool king_sampling=false;",'    bool king_sampling=false;\n#include "reply_value.inc"'),
        ("NodePtr node;bool biased=false;","NodePtr node;bool biased=false,reply_targeted=false,reply_own=false;"),
        ("            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);","""            if(reply_mode) node=value_target(attempt,reply_own);
            reply_targeted=bool(node);
            if(!reply_targeted){
            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);"""),
        ("            if(node->terminal||node->expanding)return;\n        }\n        if(expand(node,evaluator)&&biased){",
         """            if(node->terminal||node->expanding)return;
            }
        }
        const bool published=expand(node,evaluator);
        if(published && reply_targeted){
            std::lock_guard<std::mutex> guard(mutex);
            reply_published[reply_own]++;
        }
        if(published && biased){"""),
        ("        int completed=0;", "        if(reply_mode)begin_reply_allocation(rounds!=0,loop_end);\n        int completed=0;"),
        ('Metrics m;m.text("implementation","cpp");', '''Metrics m;m.text("implementation","cpp");
        if(reply_mode){
            m.set("replyBuilds",reply_builds);m.set("replyTimeouts",reply_timed_out);
            m.set("replySetup",reply_setup);m.set("replyOffers",reply_offers);
            m.text("replyExample",reply_example.empty()?"-":reply_example);
            for(int i=0;i<2;i++){
                const std::string s=i?"replyOwn":"replyOpponent";
                m.set(s+"Groups",reply_groups[i]);m.set(s+"Splits",reply_splits[i]);
                m.set(s+"Gain",reply_gain[i]);m.set(s+"Published",reply_published[i]);
            }
        }''')]
    for before,after in changes:
        code = frozen.replace(code,before,after)
    path.write_text(code)
    path = src/"brain.cpp"
    code = frozen.replace(path.read_text(),"        bool empty=false;",'''        std::string reply_allocator="off";
        if(role=="candidate" && std::getenv("FOGITOS_REPLY_VALUE"))
            reply_allocator=std::getenv("FOGITOS_REPLY_VALUE");
        if(reply_allocator!="flat" && reply_allocator!="informed" && reply_allocator!="off")
            throw std::runtime_error("unknown reply allocation");
        bool empty=false;''')
    path.write_text(frozen.replace(code,"                        auto result=bot->search->solve",'''                        bot->search->reply_mode=reply_allocator=="flat"?1:(reply_allocator=="informed"?2:0);
                        bot->search->reply_seed=opt.seed;
                        auto result=bot->search->solve'''))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",OUT/"probe"],check=True)
    data.save(OUT/"build.json",dict(release=release["sha256"],stockfish=pins["stockfish"],
        pristine=pins["pristine"],candidate=data.hash_file(OUT/"probe"),source=data.hash_file(Path(__file__)),
        protocol=data.hash_file(DESIGN),sources={f.name:data.hash_file(f) for f in src.iterdir()}))


def enroll():
    strata = defaultdict(list)
    for row in data.read(FIELD/"match-roster.json"):
        if row["arm"]=="ordinary":
            strata[row["color"],row["opponent"]].append(row)
    roster, used = [], set()
    for (side,opponent),options in sorted(strata.items()):
        count=0
        for row in sorted(options,key=lambda r:sha256(("reply-value-native-1"+r["id"]).encode()).digest()):
            if row["seed"] in used:
                continue
            used.add(row["seed"])
            dest=OUT/"cases"/row["id"]
            dest.mkdir(parents=True)
            replay=FIELD/"match"/row["id"]/"replay.json.gz"
            frames=data.frames_at(replay)
            actor=data.Stream(side)
            turns=[]
            for ply,frame in enumerate(frames[:-1]):
                bank=frame["clocks"][int(side=="black")]
                private=actor.observe(frame[side],bank)
                if private is None:
                    continue
                action=frames[ply+1]["move"]
                assert action in private["legal"]
                turns.append(dict(views=[f[side] for f in frames[max(0,ply-1):ply+1]], bank=bank,
                                  ack=frames[ply-1]["move"] if ply>=2 else "-",legal=private["legal"]))
                actor.record(action)
                if len(turns)==14:
                    break
            data.save(dest/"wire.json",dict(side=side,seed=row[side+"Seed"],turns=turns))
            roster.append(dict(id=row["id"],side=side,opponent=opponent,sourceSeed=row["seed"],
                               replay=data.hash_file(replay),wire=data.hash_file(dest/"wire.json")))
            count+=1
            if count==2:
                break
        assert count==2
    assert len(roster)==len(used)==12
    data.save(OUT/"roster.json",roster)
    return roster


def play(case):
    dest=OUT/"cases"/case["id"]
    wire=data.read(dest/"wire.json")
    rows={}
    assert data.hash_file(dest/"wire.json")==case["wire"]
    for mode,rounds in MODES:
        active=mode in ("flat","informed")
        os.environ["FOGITOS_REPLY_VALUE"]=mode if active else "off"
        args=SimpleNamespace(brain=str(OUT/("probe" if active else "pristine")),engine=str(frozen.ENGINE),
                             seed=wire["seed"],rounds=rounds)
        actor=frozen.player.Worker(args,"candidate",wire["side"][0])
        rows[mode]=[]
        try:
            for seq,turn in enumerate(wire["turns"],1):
                end=time.monotonic()+90
                actor.send(frozen.player.wire(seq,turn["ack"],"-",turn["bank"],end,turn["views"]))
                event=actor.read(end)
                assert event and event["seq"]==seq and not event["empty"] and event["choice"] in turn["legal"]
                assert ("replyBuilds" in event)==active
                if active:
                    assert event["replyOwnPublished"]+event["replyOpponentPublished"]<=event["replyOffers"]<=rounds//2
                    assert event["replyOwnGain"]>=0 and event["replyOpponentGain"]>=0
                rows[mode].append({k:v for k,v in event.items() if k in old.FIELDS or k.startswith("reply")})
        finally:
            actor.close()
    data.save(dest/"decisions.json",rows)


def grade(roster):
    total=Counter()
    examples=[]
    per_game=[]
    setup=[]
    for case in roster:
        dest=OUT/"cases"/case["id"]
        rows=data.read(dest/"decisions.json")
        wires=data.read(dest/"wire.json")["turns"]
        tally=Counter()
        for i,(wire,native,flat,signal,reference) in enumerate(zip(wires,*(rows[m] for m,_ in MODES),strict=True),1):
            assert all(e["seq"]==i and e["choice"] in wire["legal"] for e in (native,flat,signal,reference))
            assert len({e["positions"] for e in (native,flat,signal,reference)})==1
            setup.append(signal["replySetup"])
            tally.update(turns=1,changed=signal["choice"]!=flat["choice"],ordinary=native["choice"]==reference["choice"],
                         flat=flat["choice"]==reference["choice"],informed=signal["choice"]==reference["choice"],
                         positive=(signal["replyOwnGain"]+signal["replyOpponentGain"])>0,
                         samplerTimeout=sum(bool(e["samplerExpired"]) for e in (native,flat,signal,reference)))
            for side in ("Own","Opponent"):
                for field in ("Groups","Splits","Gain","Published"):
                    key="reply"+side+field
                    tally[key]+=signal[key]
            if signal["replyExample"]!="-":
                examples.append(dict(game=case["id"],turn=i,example=signal["replyExample"],positions=signal["positions"],
                    moves=[e["choice"] for e in (native,flat,signal,reference)],ownGain=signal["replyOwnGain"],
                    opponentGain=signal["replyOpponentGain"],ownPublished=signal["replyOwnPublished"],
                    opponentPublished=signal["replyOpponentPublished"]))
        tally["gamesWithChange"]=int(tally["changed"]>0)
        tally["gamesTargeted"]=int(tally["replyOwnPublished"]+tally["replyOpponentPublished"]>0)
        total.update(tally)
        per_game.append(dict(**case,metrics=dict(tally)))
    passed=(total["replyOwnPublished"]>0 and total["replyOpponentPublished"]>0 and
            total["replyOwnPublished"]+total["replyOpponentPublished"]>=12 and total["gamesTargeted"]>=4 and
            total["gamesWithChange"]>=3 and total["informed"]>=max(total["flat"],total["ordinary"]))
    rec=dict(passed=passed,totals=dict(total),medianSetupSeconds=median(setup),examples=examples,games=per_game)
    data.save(OUT/"result.json",rec)
    print(json.dumps({k:v for k,v in rec.items() if k not in ("examples","games")}),flush=True)


def main():
    OUT.mkdir()
    data.save(OUT/"protocol.json",PLAN)
    roster=enroll()
    build()
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(frozen.MODEL),
                      FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(old.PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"))
    os.environ.pop("FOGITOS_REPLY_VALUE",None)
    with patch.object(frozen,"OUT",OUT):
        frozen.parity()
    def run(case):
        subprocess.run([sys.executable,"-m","benchmarks.v7_information_cost.reply_value",case["id"]],check=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(run,roster))
    grade(roster)


if __name__=="__main__":
    if len(sys.argv)>1:
        play(next(r for r in data.read(OUT/"roster.json") if r["id"]==sys.argv[1]))
    else:
        with data.compute_slot("Test the value of private replies under equal search budgets"):
            main()
