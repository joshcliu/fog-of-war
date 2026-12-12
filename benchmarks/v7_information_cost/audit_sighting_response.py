"""Distinguish recognition of a sighting from the search choosing to examine it."""
from collections import Counter
from contextlib import closing
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from benchmarks.v7_information_cost import sighting_local as local
from benchmarks.v7_information_cost.verify_scout_exchange import exposure, referee

base, study = local.base, local.study
VALUES = dict(p=1, n=3, b=3, r=5, q=9, k=100)


def private_targets(before, after, legal, white):
    us, them = ("PNBRQK","pnbrqk") if white else ("pnbrqk","PNBRQK")
    moves = [(m,after[m.from_square],after[m.to_square]) for m in legal]
    if any(v==them[-1] for _,_,v in moves):
        return set()
    eligible = {m.uci():VALUES[v.lower()]-VALUES[a.lower()] for m,a,v in moves
                if a in us and v in them and before[m.to_square]!=v and not m.promotion}
    best = max(eligible.values(),default=0)
    return {m for m,s in eligible.items() if s==best and s>=3}


def run():
    frozen = local.audit.OUT/"result.json"
    case = next(r for r in base.read(study.OUT/"sealed.json")["cases"] if r["choice"]=="d7f5" and r["native"]=="h7h6")
    roots = next(r for r in base.read(frozen)["cases"] if r["id"]==case["id"])["roots"]
    counts = Counter()
    for root in roots:
        board = referee.FowBoard(root["fen"])
        material_loss = exposure(board,"d7f5")[0]
        before = referee.observation(board,True)
        board.push_uci("d7f5")
        after = referee.observation(board,True)
        targets = private_targets(before,after,referee.fow_moves(board),True)
        queen = any(m.endswith("f5") for m in targets)
        counts["allRoots"]+=1
        counts["eligibleQueenCapture"]+=queen
        counts["knownMaterialLoss"]+=material_loss
        counts["originalExplicitlyExpandedAfterQf5"]+=root["d7f5"]
        counts["materialLossWithEligibleQueenCapture"]+=queen and material_loss
    assert counts["knownMaterialLoss"]==next(r for r in base.read(frozen)["cases"] if r["id"]==case["id"])["actions"]["d7f5"]["exposedRoots"]
    # A separate diagnostic build enables the identical treatment only at this
    # decision and reports what the pre-existing search ranked at attempt eight.
    with TemporaryDirectory() as temp:
        src = Path(temp)/"sources"
        shutil.copytree(local.OUT/"sources",src)
        pins=base.read(local.OUT/"build.json")["sources"]
        assert all(base.hash_file(src/f)==h for f,h in pins.items())
        inc=src/"sighting_search.inc"
        inc.write_text(base.replace(inc.read_text(),"        const size_t count =",'''        for(size_t i=0;i<ordered.size();++i)if(uci(actual->actions[ordered[i]])=="d7f5"){
            std::cerr<<"diagnosticQueenRank "<<i+1<<" gap "<<actual->utilities[ordered[0]]-actual->utilities[ordered[i]]<<std::endl;
        }
        const size_t count ='''))
        brain=src/"brain.cpp"
        brain.write_text(base.replace(brain.read_text(),'sighting && std::string(sighting)=="1";',
                                      'sighting && std::string(sighting)=="1" && seq==11;'))
        binary=Path(temp)/"reporter"
        subprocess.run(["c++","-O3","-std=c++17","-pthread",brain,"-o",binary],check=True)
        os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
                          FOW_PRIOR_PYTHON=sys.executable,OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",
                          FOW_PRIOR_SCRIPT=str(study.contested.queen.refinement.PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"),
                          FOGITOS_REPORT_SIGHTING_MOVE="d7f5",FOGITOS_SIGHTING="1")
        assert case["ply"]//2+1==11
        old=local.audit.last(study.contested.REFERENCE,case)
        new=local.audit.last(binary,case)
        assert old["choice"]==case["native"] and old["positions"]==new["positions"]
        prefix=dict(case=case["id"],ply=case["ply"],seed=case["seed"],old=old["choice"],
                    changed=new["choice"],**{k:new[k] for k in
                    ("sightingLines","sightingAnswers","sightingReplies","sightingBindings","testedLines","testedExpanded")})
    base.save(local.OUT/"queen-audit-v2.json",dict(roots=dict(counts),identicalPrefix=prefix,source=base.hash_file(frozen)))
    print(counts,prefix)


if __name__=="__main__":
    with base.compute_slot("Verify visible capture on original queen decision"):
        run()
