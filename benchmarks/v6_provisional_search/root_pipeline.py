"""Measure ordinary V6 root work and model a bounded two-core schedule."""
from collections import deque
import json
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_deferred_histories import probe
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent
OUT = ROOT / "results/local-v6-root-pipeline-profile-2026-11-21-v1"


def projected(triples):
    """Main thread prepares and commits, single evaluator consumes roots in arrival order."""
    clock = engine = 0.
    pending = deque()
    for prep, evaluation, commit in triples:
        if min(prep, evaluation, commit) < 0:
            raise ValueError("nonmonotonic timing")
        clock += prep
        engine = max(clock, engine) + evaluation
        pending.append((engine, commit))
        if len(pending) == 2:
            finished, cost = pending.popleft()
            clock = max(clock, finished) + cost
    while pending:
        finished, cost = pending.popleft()
        clock = max(clock, finished) + cost
    return clock


def build(root):
    src = root / "sources"
    shutil.copytree(probe.BASE, src)
    header = src / "search.hpp"
    s = replace(header.read_text(), "    bool threat_search=false;", """    bool profile_init=false;
    std::vector<std::array<double,3>> init_costs;
    bool threat_search=false;""")
    s = replace(s, "            list=actions(node->board);", """            const double begin=profile_init?now():0.;
            list=actions(node->board);""")
    s = replace(s, "            auto values=evaluator.children", """            const double ready=profile_init?now():0.;
            auto values=evaluator.children""")
    s = replace(s, "            for(size_t i=0;i<children.size();i++)if(!children[i]->terminal)",
                "            const double scored=profile_init?now():0.;\n            for(size_t i=0;i<children.size();i++)if(!children[i]->terminal)")
    s = replace(s, "node->expanding=false;expansions++;return true;", """node->expanding=false;expansions++;
            if(profile_init) init_costs.push_back({ready-begin,scored-ready,now()-scored});
            return true;""")
    s = replace(s, "        for(auto& r:roots)expand(r.node,*evaluators[0]);", """        init_costs.clear();
        profile_init=true;
        for(auto& r:roots)expand(r.node,*evaluators[0]);
        profile_init=false;""")
    s = replace(s, '        m.fields["strategy"]=strategy.json();return', """        std::ostringstream prof;
        prof.precision(12); prof << '[';
        for(size_t i=0;i<init_costs.size();++i){
            const auto& t=init_costs[i];
            if(i) prof << ',';
            prof << '[' << t[0] << ',' << t[1] << ',' << t[2] << ']';
        }
        prof << ']'; m.fields["rootProfile"]=prof.str();
        m.fields["strategy"]=strategy.json();return""")
    header.write_text(s)
    brain = root / "brain"
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", src/"brain.cpp", "-o", brain], check=True)
    return brain


def run():
    assert projected([]) == 0 and projected([(1, 3, 1)]) == 5
    assert projected([(1, 3, 1), (2, 3, 1)]) == 8
    OUT.mkdir(exist_ok=False)
    binary = build(OUT)
    roster = json.loads((probe.LOCAL / "roster.json").read_bytes())
    refpins = json.loads((probe.LOCAL / "pins.json").read_bytes())
    assert probe.sha(probe.ENGINE) == refpins[str(probe.ENGINE.relative_to(ROOT))]
    pins = {str(p.relative_to(ROOT)): probe.sha(p) for p in
            [binary, probe.ENGINE, OUT/"sources/search.hpp", probe.LOCAL/"roster.json",
             HERE/"root_pipeline.py", HERE/"root_pipeline.md", *sorted(probe.BASE.glob("*"))] if p.is_file()}
    probe.save(OUT/"pins.json", pins)
    rows = []
    for i, spec in enumerate(roster):
        key = spec["id"] + "-" + spec["color"]
        native = probe.LOCAL / key / ("run-0.json" if i % 2 == 0 else "run-1.json")
        assert probe.sha(ROOT/spec["path"]) == spec["sha"]
        baseline = json.loads(native.read_bytes())
        trial = probe.trial(binary, spec, False, False, 12)
        probe.save(OUT/(key+".json"), trial)
        assert [probe.semantics(t) for t in trial] == [probe.semantics(t) for t in baseline], key
        serial = saved = elapsed = 0.
        roots = 0
        for t in trial:
            costs = t["rootProfile"]
            budget = sum(sum(stages) for stages in costs)
            scheduled = projected(costs)
            assert -1e-8 <= scheduled <= budget + 1e-8 and budget <= t["constructionSeconds"] + 1e-6
            serial += budget
            saved += max(0., budget - scheduled)
            elapsed += t["searchSeconds"]
            roots += len(costs)
        rows.append(dict(id=key, roots=roots, searchSeconds=elapsed, targetedSeconds=serial,
                         idealSavingsSeconds=saved, idealFraction=saved/elapsed))
    fraction = median(r["idealFraction"] for r in rows)
    probe.save(OUT/"summary.json", dict(cases=rows, decisions=sum(1 for _ in roster)*12,
               idealMedianFraction=fraction, qualifiesForImplementation=fraction >= .08, fullGames=0))
    print(json.dumps({"idealMedianFraction":fraction,"roots":sum(x["roots"] for x in rows)}))


if __name__ == "__main__":
    with compute_slot("Two-core pipeline opportunity in ordinary V6 root initialization"):
        run()
