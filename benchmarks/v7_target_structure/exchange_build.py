"""Build the opt-in player and certify its readout against the private Python reference."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

from benchmarks.v7_line_plans import study
from benchmarks.v7_target_structure import exchange_nomination as nomination

ROOT=study.ROOT
ID="local-v7-private-exchange-player-2026-11-27-v1"
PLAN=ROOT/"benchmarks/plans"/(ID+".json")
OUT=ROOT/"results"/ID
HERE=Path(__file__).resolve().parent


def register():
    parent=study.read(study.PLAN)
    paths=[Path(__file__), HERE/"exchange_search.hpp", HERE/"exchange_contract.cpp", study.PLAN,
           study.ZIP, nomination.PLAN, nomination.OUT/"decision.json", Path(study.check_native.__code__.co_filename),
           Path(study.replace.__code__.co_filename), ROOT/parent["brain"], ROOT/parent["engine"],
           *sorted((ROOT/parent["model"]).glob("*.npz"))]
    study.write(PLAN, {k:parent[k] for k in ("brain","engine","model")} | dict(id=ID,
        pins={str(p.relative_to(ROOT)):study.digest(p) for p in paths},
        flag="FOGITOS_EXCHANGE_PLAN=1 on candidate worker only. All other release flags unmodified.",
        activation="After a private sight shows the loss of one of our pieces, use the whole current belief if it has 1–64 worlds, no previous overflow and every halfmove clock is zero. Compare the native choice with all legal actions against every reply, common private continuations and the largest immediate countercapture. Protect every baseline world floor. Order candidates by frequency of checking a king to find useful complete candidates early. Keep the most valuable fully verified choice on expiry. Execute its continuation once when the actual setup, sequence, two private sights and legal menu match.",
        clock="At most 250 ms after ordinary search; retain 40 ms before its hard deadline. Test unbounded fixed-position parity separately. Measure actual elapsed in timed games.",
        gate="Build only under local compute lock. Require the fixture choice, all 43 per-world floors and its conditional policy to equal the independent Python reference. Verify expired-readout fallback and fixed-work flag-off parity in both colors. Failure stops for audit. No games in this runner. Both independent archive studies precede a fresh normal-clock match against submitted v7."))


def run():
    p=study.read(PLAN)
    assert all(study.digest(ROOT/k)==h for k,h in p["pins"].items())
    OUT.mkdir()
    src=OUT/"src"
    src.mkdir()
    try:
        with ZipFile(study.ZIP) as z:
            for key in z.namelist():
                path=Path(key)
                if path.parent==Path("native") and path.suffix in (".cpp",".inc",".hpp"):
                    (src/path.name).write_bytes(z.read(key))
        for name in ("exchange_search.hpp","exchange_contract.cpp"):
            shutil.copyfile(HERE/name,src/name)
        brain=src/"brain.cpp"
        code=study.replace(brain.read_text(), "using namespace obscuro;", '#include "exchange_search.hpp"\nusing namespace obscuro;')
        code=study.replace(code,"bool empty=false;",'bool empty=false; exchange_search::Pending exchange_pending;')
        key="choice=uci(result.first);m=std::move(result.second);"
        brain.write_text(study.replace(code,key,key+'''
                        const char* mode=std::getenv("FOGITOS_EXCHANGE_PLAN");
                        if(!prefix && mode && std::string(mode)=="1")
                            choice=uci(exchange_search::play(*bot,result.first,seq,actual,views,deadline,exchange_pending,m));'''))
        for name in ("brain","exchange_contract"):
            subprocess.run(["c++","-std=c++17","-O3","-pthread",src/(name+".cpp"),"-o",OUT/name], check=True)
        fixture=nomination.parity.fixture
        case=study.read(fixture.PLAN)["fixture"]
        frames=study.read(ROOT/case["file"])["frames"]
        turns=fixture.history.private_turns(frames,"white",case["ply"]//2+1)
        _,boards,_=fixture.history.support("white",[(a,v) for _,a,v,_ in turns])
        fens=sorted(nomination.parity.canonical(b) for b in boards)
        ref=study.read(nomination.OUT/"decision.json")
        got=json.loads(subprocess.check_output([OUT/"exchange_contract",ref["ordinary"]],
            input="\n".join(fens)+"\n",text=True,timeout=120))
        actual=study.read(nomination.exchange.OUT)["arms"][ref["selected"]]["worldFloors"]
        assert got["selected"]==ref["selected"] and got["completed"]==ref["legal"]-1
        assert got["floors"]==[actual[f]["floor"] for f in fens]
        assert got["policy"]=={"".join(row["sights"]):row["action"] for row in ref["plans"]}
        env=dict(os.environ) | study.scorer_env(ROOT,sys.executable) | dict(FOW_PRIOR_MODEL=str(ROOT/p["model"]),
            FOGITOS_EXCHANGE_PLAN="0", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
        parity={s:study.check_native(s,[(b,ROOT/p["engine"],env) for b in (ROOT/p["brain"],OUT/"brain")]) for s in study.SIDES}
        study.write(OUT/"qualification.json",dict(protocol=study.digest(PLAN),brain=study.digest(OUT/"brain"),
            privateWorlds=len(fens),policyBranches=len(got["policy"]),action=got["selected"],parity=parity))
    except BaseException as exc:
        study.write(OUT/"failure.json",dict(error=repr(exc)))
        raise


if __name__=="__main__":
    if sys.argv[1:]==["register"]: register()
    elif not sys.argv[1:]:
        with study.compute_slot(ID): run()
    else: raise SystemExit("use register or no arguments")
