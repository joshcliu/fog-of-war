"""Build the two playing arms from the archived 32-root fast updater."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v7_belief_tail.engine_study import replace_once as once, digest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARENT = ROOT / 'results/sketch5-v7-exact-belief-200-2026-11-23-v1'

def build(plan, out):
    src = out / "sources"
    shutil.copytree(PARENT/"sources",src)
    evidence = (HERE.parent/"v7_deferred_reveal/family.hpp").read_text()
    geometry = evidence[:evidence.index("static void keepFamilies")]
    path=src/"belief.cpp"
    code=once(path.read_text(),"template<bool Batch, bool Collect>", geometry+"\ntemplate<bool Batch, bool Collect>")
    code=once(code,"    bool side,started=false,pending=false;", "    uint64_t revealRejected=0;\n    bool side,started=false,pending=false;")
    code=once(code,"        const bool enemy = pool.started && !pool.pending;",
              """        const bool enemy = pool.started && !pool.pending;
        const bool filter = enemy && !pool.states.empty() && observation(pool.states.front(),pool.side)!=view;""")
    code=once(code,"auto emit = [&](Move m) { add(apply(s,m), true, !pool.side); };","""const U required=filter?mismatch(s,evidence):0;
            auto emit = [&](Move m) {
                if(required && (required&~footprint(s,m,s.turn))){
                    ++pool.revealRejected;
                    if((++pool.generated&4095)==0)checkpoint();
                    return;
                }
                add(apply(s,m), true, !pool.side);
            };""")
    path.write_text(code)
    h=src/"search.hpp"
    code=once(h.read_text(),"struct PRM {",(HERE/"score.hpp").read_text()+"\nstruct PRM {")
    anchor="    std::pair<Move,Metrics> solve("
    code=once(code,anchor,(HERE/"search.inc").read_text()+"\n"+anchor)
    code=once(code,"        int completed=0;",'''        SightingWork sight;
        const bool price=std::getenv("FOGITOS_PRICE_SIGHTING")!=nullptr;
        int completed=0;''')
    code=once(code,"                        try{while(!stop&&now()<loop_end){",'''                        bool attempted=false;
                        try{while(!stop&&now()<loop_end){
                            if(price && !attempted && worker==0 && now()>=constructed+.20*seconds){
                                attempted=true;
                                const double end=std::min(constructed+.70*seconds,loop_end);
                                if(now()+.015<end)investigate_sightings(*engine,random,end,sight);
                            }''')
    code=once(code,'        m.set("positions",belief.states.size());','''        if(price){
            m.set("sightCalls",sight.calls);m.set("sightPairs",sight.pairs);m.set("sightMass",sight.coverage);
            m.set("sightProbes",sight.probes);m.set("sightSignals",sight.signals);m.set("sightDifference",sight.difference);
            m.set("sightDirected",sight.directed);m.set("sightSeconds",sight.seconds);
        }
        m.set("positions",belief.states.size());''')
    h.write_text(code)
    b=src/"brain.cpp"
    b.write_text(once(b.read_text(),'m.flag("combinedBelief",exactEngineEnabled);',
                      'm.set("revealRejectedTotal",bot->belief.revealRejected);m.flag("combinedBelief",exactEngineEnabled);'))
    subprocess.run(["c++","-std=c++17","-O3","-pthread",b,"-o",out/"brain"],check=True)
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",src,HERE/"contract.cpp","-o",out/"contract"],check=True)
    output=subprocess.check_output([out/"contract"],text=True)
    return dict(brain=digest(out/"brain"),contract=output,sources={p.name:digest(p) for p in src.iterdir() if p.is_file()})
