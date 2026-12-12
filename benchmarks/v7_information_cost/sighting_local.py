"""Replay the four original decisions, using only the acting side's transcript."""
import os
import subprocess
import sys
from pathlib import Path
from benchmarks.v7_information_cost import scout_tree_audit as audit, sighting_build

study, base = audit.study, audit.base
HERE = Path(__file__).resolve().parent
OUT = base.ROOT / "results/local-v7-sighting-response-2026-11-22-v2"


def run():
    plan = base.read(HERE/"sighting-protocol.json")
    source = base.ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/sources"
    from zipfile import ZipFile
    release = base.read(base.ROOT/"submission/selected/current.json")
    assert base.hash_file(base.ROOT/release["archive"]) == plan["release"]
    with ZipFile(base.ROOT/release["archive"]) as z:
        for name in (n for n in z.namelist() if n.startswith("native/") and not n.endswith("/")):
            assert (source/Path(name).name).read_bytes() == z.read(name), name
    OUT.mkdir()
    sighting_build.build(source, OUT)
    subcontract = ["c++","-O3","-std=c++17","-pthread","-I",str(OUT/"sources"),str(HERE/"sighting_contract.cpp"),"-o",str(OUT/"contract")]
    subprocess.run(subcontract,check=True)
    subprocess.run([str(OUT/"contract")],check=True)
    base.save(OUT/"build.json",dict(archive=plan["release"],binary=base.hash_file(OUT/"brain"),
        contract=base.hash_file(OUT/"contract"),plan=base.hash_file(HERE/"sighting-protocol.json"),
        sources={x.name:base.hash_file(x) for x in (OUT/"sources").iterdir() if x.is_file()}))
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
                      FOW_PRIOR_PYTHON=sys.executable,OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",
                      FOW_PRIOR_SCRIPT=str(study.contested.queen.refinement.PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"))
    result=[]
    for case in base.read(study.OUT/"sealed.json")["cases"]:
        if case["native"]==case["choice"]: continue
        os.environ.update(FOGITOS_REPORT_SIGHTING_MOVE=case["choice"],FOGITOS_SIGHTING="0")
        off=audit.last(OUT/"brain",case)
        frozen=audit.last(study.contested.REFERENCE,case)
        for k in ("choice","strategy","positions","expansions","iterations","rootWorlds"):
            assert off[k]==frozen[k], (case["id"],k)
        os.environ["FOGITOS_SIGHTING"]="1"
        on=audit.last(OUT/"brain",case)
        assert on["positions"]==off["positions"] and on["choice"]!="-"
        result.append(dict(id=case["id"],side=case["side"],ply=case["ply"],oldCostMove=case["choice"],
                           frozen=off["choice"],new=on["choice"],**{k:on[k] for k in
                           ("sightingBindings","sightingLines","sightingReplies","sightingAnswers","testedLines","testedExpanded")}))
        print(result[-1], flush=True)
    assert len(result)==4 and len({r["side"] for r in result})==2
    base.save(OUT/"result.json",dict(cases=result,defaultParity=True,contract=True))


if __name__=="__main__":
    with base.compute_slot("Test sighting response on sealed private prefixes"):
        run()
