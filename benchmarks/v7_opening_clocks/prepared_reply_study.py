"""Inspect the previous tree before v7 sees the new turn; always play native v7."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.greek_gift_model.prepare_defense import OUT as ARCHIVE, ROOT, compute_slot, hash_file, read, save
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_live_forks.controller import replace
from benchmarks.public_policy.private_stream import Stream
import referee

HERE=Path(__file__).resolve().parent
DESIGN=HERE/"prepared_reply_protocol.json"
PLAN=read(DESIGN)
OUT=ROOT/"results"/PLAN["id"]
ENGINE=ROOT/"reference/assets/stockfish14"
MODEL=ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/model"
SIDE=("white","black")


def build():
    release=read(ROOT/"submission/selected/current.json")
    archive=ROOT/release["archive"]
    assert release["arenaVersion"]==7 and hash_file(archive)==release["sha256"]
    source=OUT/"sources"
    source.mkdir()
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.startswith("native/"):
                dest=source/Path(name).name
                dest.write_bytes(z.read(name))
        for f in ("0.npz","1.npz"):
            assert (MODEL/f).read_bytes()==z.read("model/"+f)
        assert Path(player.__file__).read_bytes()==z.read("player.py")
    cmd=["c++","-O3","-std=c++17","-pthread",str(source/"brain.cpp"),"-o"]
    subprocess.run([*cmd,str(OUT/"pristine")], check=True)
    target=source/"brain.cpp"
    code=replace(target.read_text(),"using namespace obscuro;","using namespace obscuro;\n#include \"prepared_reply.hpp\"")
    code=replace(code,'        bool empty=false;', '        bool last_search_complete=false;\n        bool empty=false;')
    code=replace(code,'            if(actual!="-"){','            Hist previous_history=bot?bot->history:0;\n            if(actual!="-"){')
    code=replace(code,'            Metrics m;std::string choice="-";','''            Metrics prior;
            if(last_search_complete && bot)prior=prepared_reply(*bot->search,previous_history,actual,views);
            last_search_complete=false;
            Metrics m;std::string choice="-";''')
    code=replace(code,'choice=uci(result.first);m=std::move(result.second);',
                 'choice=uci(result.first);m=std::move(result.second);last_search_complete=!prefix;')
    code=replace(code,'            m.set("seq",seq);','            m.fields.insert(prior.fields.begin(),prior.fields.end());\n            m.set("seq",seq);')
    target.write_text(code)
    shutil.copyfile(HERE/"prepared_reply.hpp",source/"prepared_reply.hpp")
    subprocess.run([*cmd,str(OUT/"probe")],check=True)
    save(OUT/"build.json",dict(archive=release["sha256"],stockfish=hash_file(ENGINE),
        sources={p.name:hash_file(p) for p in sorted(source.iterdir())}, models={n:hash_file(MODEL/n) for n in ("0.npz","1.npz")},
        protocol=hash_file(DESIGN),script=hash_file(Path(__file__)),pristine=hash_file(OUT/"pristine"),probe=hash_file(OUT/"probe")))


def parity():
    roster=read(ARCHIVE/"expert-choice-forks-roster.json")["cases"]
    records=[]
    for case in roster[:2]:
        side=case["side"]
        arms=[]
        for brain in ("pristine","probe"):
            args=SimpleNamespace(brain=str(OUT/brain),seed=2472200000,rounds=8,engine=str(ENGINE))
            worker=player.Worker(args,"candidate",side[0])
            rows=[]
            try:
                for turn in range(3):
                    ply=turn*2+SIDE.index(side)
                    frames=case["prefix"]
                    views=[f[side] for f in frames[max(0,ply-1):ply+1]]
                    actual="-" if not turn else frames[ply-1]["move"]
                    end=time.monotonic()+60
                    worker.send(player.wire(turn+1,actual,"-",180.,end,views))
                    row=worker.read(end)
                    rows.append({k:row[k] for k in ("choice","strategy","iterations","expansions","rootWorlds")})
            finally:
                worker.close()
            arms.append(rows)
        assert arms[0]==arms[1], (side,arms)
        records.append(dict(side=side,rows=arms[0]))
    save(OUT/"parity.json",records)


def bot(brain,seed,metrics):
    return [sys.executable,str(Path(player.__file__)),"--brain",str(OUT/brain),"--role","candidate",
            "--engine",str(ENGINE),"--seed",str(seed),"--metrics",str(metrics)]


def game(spec):
    seed,side,opponent=spec
    gid=f"{opponent}-{seed}-{side}"
    dest=OUT/"games"/gid
    dest.mkdir(parents=True)
    focal=bot("probe",seed,dest/"focal.jsonl")
    other=(bot("pristine",seed+1000000,dest/"opponent.jsonl") if opponent=="v7" else
           [sys.executable,str(ROOT/"vendor/mit-starter/uniform_random.py"),"--seed",str(seed+1000000)])
    commands=[focal,other] if side=="white" else [other,focal]
    names=["probe",opponent] if side=="white" else [opponent,"probe"]
    g=referee.run_match(*commands,base=180,increment=2,max_plies=20,match_id=gid,white_name=names[0],black_name=names[1])
    with gzip.open(dest/"replay.json.gz","xt") as f:
        json.dump(g,f)
    assert g["result"]!="*" and not g.get("failedSide"), (gid,g["reason"])
    native=[json.loads(line) for line in (dest/"focal.jsonl").read_text().splitlines()]
    stream=Stream(side)
    board=referee.FowBoard()
    observed=[]
    seat=SIDE.index(side)
    for ply, frame in enumerate(g["frames"][:-1]):
        assert frame[side]==referee.observation(board,seat==0)
        info=stream.observe(frame[side],frame["clocks"][seat])
        move=g["frames"][ply+1]["move"]
        if info:
            turn=ply//2+1
            assert turn<=len(native)
            n=native[turn-1]
            assert n["move"]==move and abs(n["bank"]-info["clock"])<.0001
            stream.record(move)
            if turn>=3:
                legal=set(info["legal"])
                assert legal=={m.uci() for m in referee.fow_moves(board)}
                prior=n.get("priorChoice")
                assert prior is None or prior in legal
                unchanged=g["frames"][ply-1][side]==frame[side]
                trusted=bool(prior and unchanged and n["priorUpdates"]>=8 and n["priorUnique"] and n["priorMass"]>=.9)
                def danger(action):
                    b=board.copy(stack=False)
                    b.push(b.parse_uci(action))
                    return b.is_attacked_by(b.turn,b.king(not b.turn))
                observed.append(dict(game=gid,opponent=opponent,side=side,turn=turn,ply=ply,unchanged=unchanged,
                    native=move,prior=prior,priorMass=n.get("priorMass"),updates=n.get("priorUpdates"),visits=n.get("priorVisits"),
                    source=n["decisionSource"],trusted=trusted,finalMass=n.get("strategy",{}).get(prior,0.),
                    newImmediateLoss=bool(prior and danger(prior) and not danger(move)),nativeSearchSeconds=n.get("searchSeconds"),
                    expansions=n.get("expansions"),positions=n.get("positions")))
        board.push(board.parse_uci(move))
    save(dest/"diagnostic.json",observed)
    print(gid,len(observed),flush=True)
    return observed


def describe(rows):
    has=[r for r in rows if r["prior"]]
    trusted=[r for r in rows if r["trusted"]]
    return dict(turns=len(rows), normal=sum(r["source"]=="search" for r in rows), found=len(has),
                foundAgrees=sum(r["native"]==r["prior"] for r in has), trusted=len(trusted),
                trustedGames=len({r["game"] for r in trusted}), agrees=sum(r["native"]==r["prior"] for r in trusted),
                finalPolicyIncludes=sum(r["finalMass"]>0 for r in trusted), newImmediateLosses=sum(r["newImmediateLoss"] for r in trusted),
                medianTrustedNativeSearchSeconds=median(r["nativeSearchSeconds"] for r in trusted if r["nativeSearchSeconds"] is not None)
                if any(r["nativeSearchSeconds"] is not None for r in trusted) else None)


def main():
    OUT.mkdir(exist_ok=False)
    shutil.copyfile(DESIGN,OUT/"protocol.json")
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(MODEL),
                      FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),FOW_PRIOR_PYTHON=sys.executable,
                      OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    build()
    parity()
    specs=[(seed,side,opp) for seed in PLAN["seeds"] for side in SIDE for opp in ("v7","uniform")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=[r for batch in pool.map(game,specs) for r in batch]
    all_rows=describe(rows)
    by_opp={o:describe([r for r in rows if r["opponent"]==o]) for o in ("v7","uniform")}
    advance=(all_rows["trusted"]>=20 and all_rows["trustedGames"]>=8 and all(v["trusted"] for v in by_opp.values())
             and all_rows["agrees"]>=.9*all_rows["trusted"] and all_rows["newImmediateLosses"]==0)
    summary=dict(games=len(specs),all=all_rows,byOpponent=by_opp,byColor={s:describe([r for r in rows if r["side"]==s]) for s in SIDE},
                 byObservation={k:describe([r for r in rows if r["unchanged"]==u]) for k,u in (("unchanged",True),("changed",False))},advance=bool(advance))
    save(OUT/"result.json",summary)
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    with compute_slot("Probe v7's previous-turn suggestions in natural opening games"):
        main()
