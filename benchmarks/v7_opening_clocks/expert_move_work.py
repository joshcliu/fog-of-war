"""Measure root rankings at different search budgets on archived private decisions."""
from collections import defaultdict
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import random
import shutil
from statistics import mean, median
import subprocess
import sys
import time
from types import SimpleNamespace

from benchmarks.greek_gift_model.prepare_defense import OUT, ROOT, compute_slot, hash_file, read, save
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_live_forks.controller import replace

DESIGN = Path(__file__).with_name("expert_move_work_protocol.json")
FROZEN = ROOT / "results/sketch5-v7-reserve-independent-2026-11-22-v1"
ROSTER = OUT / "expert-choice-forks-roster.json"
ARMS = ("ordinary", "repeat", "reserve", "six")
ENGINE = ROOT / "reference/assets/stockfish14"


def build(folder):
    p = read(FROZEN/"protocol.json")
    desc = read(FROZEN/"build.json")
    assert desc["brain"] == p["fixedBinary"] == hash_file(FROZEN/"brain")
    assert desc["sources"] == {f.name:hash_file(f) for f in (FROZEN/"sources").iterdir() if f.is_file()}
    files = ROOT/p["frozenExperiment"]/"model"
    for f in files.glob("*.npz"):
        assert hash_file(f) == p["remoteHashes"][str(f.relative_to(ROOT))]
    server = ROOT/"benchmarks/v6_tactical_sampler/server.py"
    assert hash_file(server) == p["hashes"].get(str(server.relative_to(ROOT)), p["remoteHashes"].get(str(server.relative_to(ROOT))))
    os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(files),
                      FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(server),OMP_NUM_THREADS="1",
                      OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    dest = folder/"sources"
    shutil.copytree(FROZEN/"sources",dest)
    brain = dest/"brain.cpp"
    text = replace(brain.read_text(),"std::min(1.,std::max(.01,(bank-elapsed-.5)/2))",
                   'std::min(!prefix && std::getenv("FOGITOS_LAB_SIX") ? 6. : 1.,std::max(.01,(bank-elapsed-.5)/2))')
    brain.write_text(replace(text, "choice=uci(result.first);m=std::move(result.second);", """choice=uci(result.first);m=std::move(result.second);
                        if(!prefix && bot->search->actual){
                            const auto& root=*bot->search->actual;
                            Metrics ranks;
                            for(size_t i=0;i<root.actions.size();i++)
                                ranks.set(uci(root.actions[i]),root.utilities.at(i));
                            m.fields["labRootUtilities"]=ranks.json();
                        }"""))
    subprocess.run(["c++","-std=c++17","-O3","-pthread",str(brain),"-o",str(folder/"brain")],check=True)
    save(folder/"identity.json", dict(binary=hash_file(folder/"brain"), changedFile=hash_file(brain),
         frozenSource=hash_file(FROZEN/"build.json"),model=[hash_file(f) for f in sorted(files.glob("*.npz"))],
         server=hash_file(server), stockfish=hash_file(ENGINE), design=hash_file(DESIGN), roster=hash_file(ROSTER),
         source=hash_file(Path(__file__)), platform=sys.platform))


def trial(folder, arm, case, seed, rounds=0):
    os.environ["FOGITOS_BANK_RESERVE"] = "on" if arm == "reserve" else "off"
    os.environ.pop("FOGITOS_LAB_SIX",None)
    if arm == "six":
        os.environ["FOGITOS_LAB_SIX"] = "1"
    cfg = SimpleNamespace(brain=str(folder/"brain"),seed=seed,engine=str(ENGINE),rounds=rounds)
    side = case["side"]
    seat = int(side == "black")
    bot = Worker(cfg,"candidate",side[0])
    prefix = []
    try:
        frames = case["prefix"]
        assert len(frames) == case["ply"]+1 and case["ply"] % 2 == seat
        for i in range(seat,len(frames),2):
            bank = frames[i]["clocks"][seat]
            final = i == case["ply"]
            views = [f[side] for f in frames[max(0,i-1):i+1]]
            chosen = "-" if final else frames[i+1]["move"]
            t = time.monotonic()
            end = t + (bank - min(2.,bank*.25) if final else 90.)
            bot.send(wire(len(prefix)+1,"-",chosen,bank,end,views))
            row = bot.read(end+2)
            assert row and row["seq"]==len(prefix)+1 and (final or row["choice"]==chosen)
            if final:
                ranks = row.get("labRootUtilities",{})
                if not all(k in ranks and isfinite(ranks[k]) for k in (case["native"],case["expert"])):
                    return dict(prefix=prefix, error="missing finite paired utilities",row=row)
                return dict(prefix=prefix, ranking="expert" if ranks[case["expert"]]>ranks[case["native"]] else "native",
                    values={k:ranks[case[k]] for k in ("native","expert")}, choice=row["choice"],
                    freeChoice="expert" if row["choice"]==case["expert"] else "native" if row["choice"]==case["native"] else "other",
                    elapsed=time.monotonic()-t, metrics={k:row.get(k) for k in
                    ("positions","rootWorlds","iterations","expansions","searchSeconds","clockAdded","samplerExpired","strategy")})
            prefix.append({k:row[k] for k in ("choice","positions","rootWorlds","iterations","strategy")})
    finally:
        bot.close()


def collect(out, cases, design):
    for i,case in enumerate(cases):
        order=sorted(ARMS,key=lambda arm:sha256((case["id"]+"/"+arm).encode()).digest())
        arms={}
        for arm in order:
            arms[arm]=trial(out,arm,case,design["firstSeed"]+i)
        first=arms["ordinary"]["prefix"]
        equal=all(a["prefix"]==first for a in arms.values())
        save(out/("case-"+case["id"]+".json"),dict(id=case["id"],side=case["side"],order=order,seed=design["firstSeed"]+i,
             samePrefix=equal,arms=arms))
        print(case["id"],"matched prefix",equal,flush=True)
    files=sorted(out.glob("case-*.json"))
    assert {f.stem.removeprefix("case-") for f in files}=={c["id"] for c in cases}
    save(out/"sealed.json",dict(files={f.name:hash_file(f) for f in files}, roster=hash_file(ROSTER),design=hash_file(DESIGN)))


def grade(out):
    sealed=read(out/"sealed.json")
    assert all(hash_file(out/f)==h for f,h in sealed["files"].items())
    audited=ROOT/"results/sketch5-v7-expert-choice-forks-2026-11-22-v1/independent-final-48-d6d8b7c859.json"
    labels={c["id"]:c for c in read(audited)["origins"]}
    cases={c["id"]:c for c in read(ROSTER)["cases"]}
    assert len(labels)==len(cases)==len(sealed["files"])==24
    rows,invalid=[],[]
    for file in sealed["files"]:
        x=read(out/file)
        arms=x["arms"]; label=labels[x["id"]]
        assert all(label[k]==cases[x["id"]][k] for k in ("side","native","expert"))
        if not x["samePrefix"] or any("error" in a for a in arms.values()):
            invalid.append(x["id"]);continue
        assert len(label["pairs"])==2
        value={opt:sum(p["scores"][opt] for p in label["pairs"]) for opt in ("native","expert")}
        rows.append(dict(id=x["id"],side=x["side"],arms=arms,
            points={a:value[m["ranking"]] for a,m in arms.items()}))
    summaries={}
    for arm in ARMS:
        effects=defaultdict(list)
        for r in rows:
            effects[r["side"]].append((r["points"][arm]-r["points"]["ordinary"])/2)
        valid=bool(effects["white"] and effects["black"])
        rng=random.Random(2472530042)
        draws=sorted(mean([*rng.choices(effects["white"],k=len(effects["white"])),*rng.choices(effects["black"],k=len(effects["black"]))])
                     for _ in range(4000)) if valid else []
        changes=sum(r["arms"][arm]["ranking"]!=r["arms"]["ordinary"]["ranking"] for r in rows)
        gain=mean(effects["white"]+effects["black"]) if rows else None
        pts=sum(r["points"][arm] for r in rows)
        summaries[arm]=dict(cases=len(rows),points=pts,perColor={s:mean(d) for s,d in effects.items() if d},
            interval=[draws[99],draws[3899]] if draws else None,gain=gain,changes=changes,
            outsideMenu=sum(r["arms"][arm]["freeChoice"]=="other" for r in rows),
            medianSeconds=median(r["arms"][arm]["elapsed"] for r in rows) if rows else None,
            medianExpansions=median(r["arms"][arm]["metrics"]["expansions"] for r in rows) if rows else None,
            advance=arm in ("six","reserve") and len(rows)==24 and changes>=6 and gain>=.08 and draws[99]>0
                and pts>sum(r["points"]["repeat"] for r in rows) and all(mean(d)>=0 for d in effects.values()))
    info=dict(arms=summaries,invalid=invalid,terminalAudit=hash_file(audited),predictions=hash_file(out/"sealed.json"))
    save(out/"result.json",info)
    print(json.dumps(info,indent=2))


def main():
    design=read(DESIGN);out=ROOT/"results"/design["study"]
    out.mkdir(exist_ok=False)
    cases=read(ROSTER)["cases"]
    assert len(cases)==len({c["opening"] for c in cases})==24
    build(out)
    collect(out,cases,design)
    grade(out)


if __name__=="__main__":
    with compute_slot("Measure search rankings at expert disagreements on the local Mac"):
        main()
