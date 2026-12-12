"""Compare belief-wide and first-board initialization under the deployed search."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.greek_gift_model import trajectory_posterior as data
from benchmarks.v7_opening_clocks import prepared_reply_study as frozen
from benchmarks.public_policy.private_stream import Stream

HERE = Path(__file__).resolve().parent
PLAN = data.read(HERE / "protocol.json")
OUT = data.ROOT / "results" / PLAN["id"]
HASH = "c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258"
FEATURES = ("choice", "strategy", "iterations", "expansions", "rootWorlds", "positions",
            "initialUpdates", "initialRoots", "initialFirst", "initialCombined")


def build():
    archived = data.read(data.ROOT / "submission/selected/current.json")
    release = data.ROOT / archived["archive"]
    assert archived["arenaVersion"] == 7 and data.hash_file(release) == archived["sha256"] == HASH
    pins = data.read(frozen.OUT / "build.json")
    assert data.hash_file(frozen.ENGINE) == pins["stockfish"] and data.hash_file(frozen.OUT / "pristine") == pins["pristine"]
    src = OUT / "sources"
    src.mkdir(exist_ok=True)
    with ZipFile(release) as z:
        for name in z.namelist():
            if not name.endswith("/") and name.startswith("native/"):
                (src / Path(name).name).write_bytes(z.read(name))
            if name.startswith("benchmarks/") and name.endswith(".py"):
                path = OUT / "inference" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(z.read(name))
        assert Path(frozen.player.__file__).read_bytes() == z.read("player.py")
        for name in ("0.npz", "1.npz"):
            assert (frozen.MODEL / name).read_bytes() == z.read("model/" + name)
    shutil.copy2(frozen.OUT / "pristine", OUT / "pristine")
    for f in ("initial_policy.hpp", "root.inc", "contract.cpp"):
        shutil.copy2(HERE / f, src / ("seed_contract.cpp" if f == "contract.cpp" else f))
    search = src / "search.hpp"
    code = frozen.replace(search.read_text(), "class Search {", '#include "initial_policy.hpp"\nclass Search {')
    code = frozen.replace(code, '    bool king_sampling=false;', '    bool king_sampling=false;\n#include "root.inc"')
    code = frozen.replace(code, '        selector=std::make_shared<Info>', '''        if(use_information_seed)seed_private_root(history);
        selector=std::make_shared<Info>''')
    code = frozen.replace(code, 'Metrics m;m.text("implementation","cpp");', '''Metrics m;m.text("implementation","cpp");
        if(use_information_seed){
            m.set("initialUpdates",seed_updates);m.set("initialRoots",seed_roots);
            m.text("initialFirst",first_choice<0?"-":uci(actual->actions.at(first_choice)));
            m.text("initialCombined",combined_choice<0?"-":uci(actual->actions.at(combined_choice)));
        }''')
    search.write_text(code)
    brain = src / "brain.cpp"
    code = frozen.replace(brain.read_text(), '        bool empty=false;', '''        const char* seed_flag=std::getenv("FOGITOS_INFORMATION_SEED");
        const bool use_seed=role=="candidate"&&seed_flag&&std::string(seed_flag)=="1";
        bool empty=false;''')
    brain.write_text(frozen.replace(code, '                        auto result=bot->search->solve', '''                        bot->search->use_information_seed=use_seed;
                        auto result=bot->search->solve'''))
    for source, binary in (("seed_contract.cpp", "contract"), ("brain.cpp", "probe")):
        subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", src/source, "-o", OUT/binary], check=True)
    subprocess.run([OUT/"contract"], check=True)
    data.save(OUT/"build.json", {"release": HASH, "probe": data.hash_file(OUT/"probe"),
              "pristine":pins["pristine"], "stockfish":pins["stockfish"],
              "sources": {p.name: data.hash_file(p) for p in src.iterdir()}})


def enroll():
    groups = defaultdict(list)
    for spec in data.read(data.FIELD / "match-roster.json"):
        if spec["arm"] == "off":
            groups[spec["opponent"], spec["color"]].append(spec)
    def rank(r):
        return sha256(("information-seed-v1|" + r["id"]).encode()).hexdigest()
    roster = []
    for specs in groups.values():
        for spec in sorted(specs, key=rank)[:3]:
            side, gid = spec["color"], spec["id"]
            path = data.FIELD / "match" / gid / "replay.json.gz"
            frames = data.frames_at(path)
            stream = Stream(side)
            turns = []
            for ply, frame in enumerate(frames[:-1]):
                if len(turns) == 12:
                    break
                bank = frame["clocks"][int(side == "black")]
                feat = stream.observe(frame[side], bank)
                if feat is None:
                    continue
                move = frames[ply+1]["move"]
                assert move in feat["legal"]
                turns.append(dict(views=[f[side] for f in frames[max(0, ply-1):ply+1]], bank=bank,
                                  ack=frames[ply-1]["move"] if ply>=2 else "-", legal=feat["legal"]))
                stream.record(move)
            folder = OUT / "cases" / gid
            folder.mkdir(parents=True, exist_ok=True)
            data.save(folder/"private.json", dict(side=side, seed=spec[side+"Seed"], turns=turns))
            roster.append(dict(id=gid, side=side, opponent=spec["opponent"], replay=data.hash_file(path),
                               wire=data.hash_file(folder/"private.json")))
    assert len(roster)==18 and len(groups)==6
    data.save(OUT/"roster.json", roster)
    return roster


def play(case):
    folder = OUT / "cases" / case["id"]
    wire = data.read(folder/"private.json")
    scores={}
    for name, rounds, shift in (("native",8,0),("combined",8,0),("long",48,0),("otherLong",48,3000000)):
        os.environ["FOGITOS_INFORMATION_SEED"] = str(int(name=="combined"))
        arg = SimpleNamespace(brain=str(OUT/"probe"), seed=wire["seed"]+shift, rounds=rounds, engine=str(frozen.ENGINE))
        worker = frozen.player.Worker(arg, "candidate", wire["side"][0])
        rows=[]
        try:
            for i,t in enumerate(wire["turns"],1):
                end=time.monotonic()+90.
                worker.send(frozen.player.wire(i,t["ack"],"-",t["bank"],end,t["views"]))
                event=worker.read(end)
                assert event and not event["empty"] and event["choice"] in t["legal"] and event["seq"]==i
                assert ("initialUpdates" in event)==(name=="combined")
                rows.append({k:event[k] for k in FEATURES if k in event})
        finally:
            worker.close()
        scores[name]=rows
    data.save(folder/"decisions.json", scores)


def grade(roster):
    records=[]
    for case in roster:
        rows=data.read(OUT/"cases"/case["id"]/"decisions.json")
        for turn,(native,modified,ref,other_ref) in enumerate(zip(*(rows[k] for k in ("native","combined","long","otherLong")),strict=True),1):
            flipped = modified["initialCombined"] not in ("-", modified["initialFirst"])
            assert not flipped or modified["initialUpdates"]==0 and modified["initialRoots"]>=2
            refs=[ref["choice"],other_ref["choice"]]
            records.append(dict(game=case["id"],opponent=case["opponent"],side=case["side"],turn=turn,
                       first=modified["initialFirst"], combined=modified["initialCombined"], flipped=flipped,
                       rootCount=modified["initialRoots"], previousUpdates=modified["initialUpdates"], refs=refs,
                       moves=[native["choice"],modified["choice"]],
                       agreementGain=(refs.count(modified["choice"])-refs.count(native["choice"]))/2))
    data.save(OUT/"comparisons.json", records)
    def batch(rows):
        by_game=defaultdict(list)
        for r in rows: by_game[r["game"]].append(r["agreementGain"])
        return [mean(v) for v in by_game.values()]
    strata=defaultdict(list)
    for c in roster:
        strata[c["opponent"],c["side"]].extend(batch([r for r in records if r["game"]==c["id"]]))
    rng=random.Random(2684400001)
    boot=sorted(mean(x for s in strata.values() for x in rng.choices(s,k=len(s))) for _ in range(4000))
    flips=[r for r in records if r["flipped"]]
    changes=[r for r in flips if len(set(r["moves"]))>1]
    later=[r for r in changes if (r["turn"],r["side"])!=(1,"black")]
    gain=mean(batch(records))
    rivals={o:mean(batch([r for r in records if r["opponent"]==o])) for o in sorted({c["opponent"] for c in roster})}
    later_gain=mean(batch([r for r in records if r["turn"]>1]))
    result=dict(games=len(roster), turns=len(records), flips=len(flips), fresh=sum(r["previousUpdates"]==0 for r in records),
                flippedGames=len({r["game"] for r in flips}), changedAtFlip=len(changes),
                laterChangedGames=len({r["game"] for r in later}), gain=gain, interval=[boot[99],boot[3899]],
                laterGain=later_gain,rivals=rivals, referenceAgreement=mean(r["refs"][0]==r["refs"][1] for r in records),
                passes=len(flips)>=12 and len({r["game"] for r in flips})>=6 and len(changes)>=3
                and len({r["game"] for r in later})>=2 and gain>=.04 and boot[99]>0 and later_gain>0
                and min(rivals.values())>=0)
    data.save(OUT/"result.json",result)
    print(json.dumps(result))


def main():
    OUT.mkdir(exist_ok=True)
    data.save(OUT/"protocol.json",PLAN)
    if not (OUT/"build.json").is_file():
        build()
    os.environ.update(FOW_TACTICAL32="tactical",FOW_PRIOR_MODEL=str(frozen.MODEL),
                      FOW_PRIOR_PYTHON=sys.executable,FOW_STREAMED_SEARCH="0",
                      FOW_PRIOR_SCRIPT=str(OUT/"inference/benchmarks/v6_tactical_sampler/server.py"))
    os.environ.pop("FOGITOS_INFORMATION_SEED",None)
    with patch.object(frozen,"OUT",OUT):
        frozen.parity()
    roster=enroll()
    def worker(case):
        if not (OUT/"cases"/case["id"]/"decisions.json").exists():
            subprocess.run([sys.executable,"-m",__spec__.name,case["id"]],check=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(worker,roster))
    grade(roster)


if __name__=="__main__":
    if len(sys.argv)>1:
        play(next(r for r in data.read(OUT/"roster.json") if r["id"]==sys.argv[1]))
    else:
        with data.compute_slot("Test information-set initialization against two higher-work v7 references"):
            main()
