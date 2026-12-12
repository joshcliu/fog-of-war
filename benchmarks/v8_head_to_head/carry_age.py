"""Tag frozen search nodes with the turn on which v7 evaluated them."""
from collections import Counter
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from benchmarks.v7_information_cost import clock_cost_forks, private_move_order
from benchmarks.v7_information_cost.order_refinement import OUT as PRIOR_PANEL

base,study=private_move_order.base,private_move_order.study
OUT=base.ROOT/"results/local-v7-two-turn-carry-age-2026-11-22-v1"
MARK='m.set("positions",belief.states.size());'
REPORT="""
        int coming=ply(belief.states.front());
        int from_last=0, two_old=0, last_expanded=0, two_expanded=0, oldest=0;
        int positive_old=0, positive_expanded=0;
        for(size_t i=0;i<weighted.size();++i){
            const auto &node=weighted[i].first;
            int age=coming-node->born_at_ply;
            assert(age>=0 && age%2==0);
            from_last+=age>=2;
            two_old+=age>=4;
            positive_old+=age>=4 && weights[i]>0.;
            oldest=std::max(oldest,age/2);
            if(node->children.empty())continue;
            // All children are evaluated and published together during one expansion.
            int expansion_age=coming-node->children.front()->born_at_ply;
            last_expanded+=expansion_age>=2;
            two_expanded+=expansion_age>=4;
            positive_expanded+=expansion_age>=4 && weights[i]>0.;
        }
        m.set("ageCarried",from_last);m.set("ageTwo",two_old);m.set("ageOldest",oldest);
        m.set("ageExpanded",last_expanded);m.set("ageTwoExpanded",two_expanded);
        m.set("agePositiveTwo",positive_old);m.set("agePositiveExpandedTwo",positive_expanded);
"""
KEYS=("choice","strategy","positions","carriedWorlds","offPathWorlds","iterations","expansions","rootWorlds")


def run():
    OUT.mkdir()
    panel=base.read(PRIOR_PANEL/"roster.json")
    counts=Counter()
    roster=[]
    for r in panel:
        key=(r["opponent"],r["side"])
        if counts[key]<2:
            roster.append(r)
            counts[key]+=1
    assert len(counts)==6 and len(roster)==12
    base.save(OUT/"protocol.json",dict(roster=roster,turns=12,rounds=24,
        measure="Original twelve private decisions or earlier terminal. Both colors, two games per color and three opponents, selected by original ID order before looking at outputs. Count exact own-history roots and fully evaluated child menus created at least four plies ago, including the positive current root-weight subset. Two-own-turn reuse eligible from decision three onward. Compare tagged and untouched v7 on every observed search. Reuse describes fixed-work replays; it assigns no game points."))
    reference,pins=clock_cost_forks.prepare_engine()
    release=base.read(base.ROOT/"submission/selected/current.json")
    assert release["sha256"]==pins["archive"]
    cases=[]
    with TemporaryDirectory() as tmp:
        src=Path(tmp)
        with ZipFile(base.ROOT/release["archive"]) as z:
            for name in z.namelist():
                if name.startswith("native/") and not name.endswith("/"):
                    (src/Path(name).name).write_bytes(z.read(name))
        h=src/"search.hpp"
        s=base.replace(h.read_text(),"    State board;","    int born_at_ply=-1;\n    State board;")
        s=base.replace(s,"    void construct(const Pool& belief,Hist history) {",
                       "    int report_ply=-1;\n    void construct(const Pool& belief,Hist history) {\n        report_ply=ply(belief.states.at(0));")
        s=base.replace(s,"node->board=board;node->histories=histories;",
                       "node->born_at_ply=report_ply;node->board=board;node->histories=histories;")
        h.write_text("#include <cassert>\n"+base.replace(s,MARK,REPORT+MARK))
        binary=src/"tagged"
        subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",binary],check=True)
        base.save(OUT/"build.json",dict(native=base.hash_file(reference),tagged=base.hash_file(binary),
                  source=base.hash_file(h),release=pins["archive"],study=base.hash_file(Path(__file__))))
        for spec in roster:
            fs=study.frames_of(spec)
            def run_seat(brain):
                return dict(study.private_turns(brain,spec["side"],spec["seed"],fs,12))
            old,new=run_seat(reference),run_seat(binary)
            assert old.keys()==new.keys()
            for ply,r in new.items():
                assert all(old[ply].get(k)==r.get(k) for k in KEYS),(spec["id"],ply)
                if "ageTwo" in r:
                    assert 0<=r["ageTwoExpanded"]<=r["ageTwo"]<=r["ageCarried"]<=r["rootWorlds"]
                    assert r["ageCarried"]==r["carriedWorlds"]-r["offPathWorlds"]
                cases.append(dict(game=spec["id"],side=spec["side"],ply=ply,
                                  **{k:v for k,v in r.items() if k.startswith("age") or k=="rootWorlds"}))
    base.save(OUT/"cases.json",cases)
    eligible=[r for r in cases if r["ply"]>=4 and "ageTwo" in r]
    num=lambda key:sum(r[key]>0 for r in eligible)
    result=dict(games=len(roster),decisions=len(cases),eligible=len(eligible),oneTurnCarried=num("ageCarried"),
                twoTurnCarried=num("ageTwo"),oneTurnMenu=num("ageExpanded"),twoTurnMenu=num("ageTwoExpanded"),
                positiveTwo=num("agePositiveTwo"),positiveTwoMenu=num("agePositiveExpandedTwo"),
                oldest=max(r["ageOldest"] for r in eligible))
    base.save(OUT/"result.json",result)
    print(result,flush=True)


if __name__=="__main__":
    with base.compute_slot("Measure age of re-used frozen-v7 search nodes"):
        run()
