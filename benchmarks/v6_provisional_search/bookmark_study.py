"""Paired fixed-private-history replay of the checkpoint cursor and its frozen comparator."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_thp.launch import state
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_provisional_search import study

HERE=Path(__file__).resolve().parent


def stage_source(directory):
    source=(HERE/"preview.hpp").read_text()
    source=replace(source,"class Shadow {",(HERE/"bookmark.inc").read_text()+"\nclass Shadow {")
    source=replace(source,"    bool exhausted = false;","    Bookmark bookmark;\n    bool backfill=std::getenv(\"FOW_BOOKMARK\")!=nullptr;\n    bool exhausted = false;")
    source=replace(source,"history(0) {","history(0), bookmark(seed) {")
    source=replace(source,"        pool.pending = source.pending;","        if (backfill) bookmark.anchor(source,indices);\n        pool.pending = source.pending;")
    source=replace(source,"        Answer out;","        Answer out;\n        if (backfill) bookmark.append(packet);")
    source=replace(source,'        out.metrics.set("survivors",pool.states.size());','''        if (backfill && exhausted) {
            double stop=std::min(started+.60,deadline-.40);
            auto recovered=bookmark.catch_up(stop);
            if (!recovered.empty()) {
                pool.states.swap(recovered);
                pool.pending=false;pool.started=true;exhausted=false;
                out.metrics.set("backfilled",pool.states.size());
            }
        }
        out.metrics.set("bookmarkCursor",backfill?bookmark.visited():0);
        out.metrics.set("bookmarkBoards",backfill?bookmark.anchor_size():0);
        out.metrics.set("survivors",pool.states.size());''')
    (directory/"preview.hpp").write_text(source)
    replay=(HERE/"replay.cpp").read_text()
    replay=replace(replay,"        bool first=true,full_live=true;","        const auto anchor_overflows=full.overflow_updates;\n        bool first=true,full_live=true;")
    replay=replace(replay,'            m.set("overflows",full.overflow_updates);','''            m.set("overflows",full.overflow_updates);
            if (full.overflow_updates==anchor_overflows && !answer.roots.empty()) {
                std::unordered_set<State,Hash> missing(answer.roots.begin(),answer.roots.end());
                for (const auto& state:full.states) {
                    missing.erase(state);
                    if (missing.empty()) break;
                }
                if (!missing.empty()) throw std::runtime_error("Invalid provisional board at current endpoint");
                m.set("checkedFullMembership",answer.roots.size());
            }''')
    replay=replace(replay,"        Shadow helper(side,seed,argv[3]);",'''        std::string name=std::string(argv[0])+".startup.lock";
        int fd=open(name.c_str(),O_RDWR|O_CREAT|O_CLOEXEC,0600);
        if(fd<0 || flock(fd,LOCK_EX)) throw std::runtime_error("UCI startup lock");
        Shadow helper(side,seed,argv[3]);
        close(fd);''')
    (directory/"replay.cpp").write_text("#include <sys/file.h>\n"+replay)


def main(path):
    if state()!=1: raise RuntimeError("THP-off launcher required")
    plan=study.read(path)
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]):
        for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
            if study.digest(ROOT/name)!=pin: raise RuntimeError("Input changed: "+name)
        out.mkdir(exist_ok=False)
        shutil.copyfile(path,out/"protocol.json")
        sources=out/"source"
        sources.mkdir()
        stage_source(sources)
        exe=out/"preview"
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",ROOT/plan["sources"],sources/"replay.cpp","-o",exe],check=True)
        cases=plan["cases"]
        allocation=hardware(plan["resources"],len(cases))
        lanes=allocation["lanes"]
        study.save(out/"allocation.json",allocation)
        outputs={}
        # Separate passes avoid two timings on the same assigned cores. Rotate
        # order by case so neither algorithm always gets the warmed prefix.
        for index in range(2):
            for start in range(0,len(cases),len(lanes)):
                def run_case(i):
                    option=(i+index)%2
                    dest=out/f"{i}-{option}"
                    # Use a separate process so enabling the flag never affects a peer.
                    env=dict(os.environ)
                    env.pop("FOW_BOOKMARK",None)
                    if option: env["FOW_BOOKMARK"]="1"
                    call=[sys.executable,"-Bu",__file__,str(path),str(i),str(dest),*map(str,lanes[i%len(lanes)])]
                    subprocess.run(call,env=env,check=True)
                    return (i,option),study.read(dest/"result.json")["turns"]
                with ThreadPoolExecutor(max_workers=len(lanes)) as workers:
                    outputs.update(workers.map(run_case,range(start,min(start+len(lanes),len(cases)))))
        report={}
        for group in ("development","validation","fast"):
            indices=[i for i,c in enumerate(cases) if c["group"]==group]
            measures={}
            for option in (0,1):
                episodes=[outputs[i,option] for i in indices]
                rows=[r for episode in episodes for r in episode]
                measures[str(option)]=dict(episodes=len(episodes),turns=len(rows),usable=sum(r["usable"] for r in rows),
                    firstTimely=sum(e[0]["fasterThanFull"] for e in episodes),
                    backfilled=sum(bool(r.get("backfilled")) for r in rows),
                    saved=sum(r["standbyLosesKing"] and not r["chosenLosesKing"] for r in rows),
                    exposed=sum(r["chosenLosesKing"] and not r["standbyLosesKing"] for r in rows))
            for i in indices:
                x,y=outputs[i,0],outputs[i,1]
                assert len(x)==len(y)
                assert all((a["turn"],a["fullCount"],a["referenceExposed"],a["standby"],a["bank"])==
                           (b["turn"],b["fullCount"],b["referenceExposed"],b["standby"],b["bank"]) for a,b in zip(x,y))
            report[group]=measures
        valid=report["validation"]
        off,on=valid["0"],valid["1"]
        report["eligibleForLiveForks"]=(on["episodes"]>=3 and on["usable"]>=.75*on["turns"] and
            on["usable"]>off["usable"] and on["backfilled"]>0 and on["saved"]>=on["exposed"] and
            on["exposed"]<=off["exposed"])
        study.save(out/"summary.json",dict(**report,binary=study.digest(exe),
                    sources={f.name:study.digest(f) for f in sources.iterdir()}))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)==2:
        main(path)
    else:
        plan=study.read(path)
        study.run_case(plan["cases"][int(sys.argv[2])],Path(sys.argv[3]),ROOT/plan["output"]/"preview",
                       ROOT/plan["engine"],list(map(int,sys.argv[4:])))

