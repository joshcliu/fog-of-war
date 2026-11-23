"""Build the opt-in updater against the archived playing brain."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base, out):
    sources = out / "sources"
    shutil.copytree(base, sources)
    belief = sources / "belief.cpp"
    source = belief.read_text()
    left = source.index("int fb_observe(")
    right = source.index("int fb_move(", left)
    update = source[left:right]
    add = update.index("        auto add=")
    accepted = update.index("            if(sampling)", add)
    close = update.index("        };", accepted)
    store = "        auto store=[&](const State& child) {\n" + update[accepted:close] + "        };\n"
    update = update[:add] + store + update[add:accepted] + "            store(child);\n" + update[close:]
    begin = update.index("        for(const auto& s:pool.states)")
    end = update.index("        std::vector<State> committed;", begin)
    loop = (HERE / "enumerate.inc").read_text()
    loop = replace(loop, "uint64_t generated=0;", "double cpu=0.; uint64_t generated=0;")
    loop = replace(loop, "Block block;", """Block block;
            auto cpu_start=thread_cpu();
#ifdef __linux__
            if(audit_helper_name) pthread_setname_np(pthread_self(),"fog-belief");
#endif""")
    loop = replace(loop, "return block;", "block.cpu=thread_cpu()-cpu_start; return block;")
    loop = replace(loop, "pool.generated+=block.generated;", """stats.helper_cpu+=block.cpu;
        ++stats.blocks;
        auto merge=Clock::now();
        pool.generated+=block.generated;""")
    loop = replace(loop, "for(const auto& child:block.accepted) store(child);",
                   "for(const auto& child:block.accepted) store(child);\n"
                   "        stats.merge_seconds+=std::chrono::duration<double>(Clock::now()-merge).count();")
    update = replace(update, update[begin:end], loop)
    update = replace(update, "int fb_observe(void* p,const char* view,double seconds)",
                     "int parallel_observe(void* p,const char* view,double seconds, UpdateStats& stats)")
    prelude = """#include <future>
#include <ctime>
#include <cstdlib>
#ifdef __linux__
#include <pthread.h>
#endif
struct UpdateStats {
    size_t blocks=0, largest_parent_count=0;
    double helper_cpu=0.,merge_seconds=0.;
};
static bool audit_helper_name=false;
static double thread_cpu() {
    timespec stamp{};
    if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&stamp)) throw std::runtime_error("thread clock");
    return stamp.tv_sec+1e-9*stamp.tv_nsec;
}
"""
    belief.write_text("#include <stdexcept>\n" + prelude + source + "\n" + update)
    brain = sources / "brain.cpp"
    code = replace(brain.read_text(), "        Fallback fallback", """        const char* setting=std::getenv("FOW_BELIEF_THREADS");
        if(setting && std::string(setting)!="1" && std::string(setting)!="2")
            throw std::runtime_error("FOW_BELIEF_THREADS must be 1 or 2");
        const bool parallel_update=role=="candidate" && setting && std::string(setting)=="2";
        audit_helper_name=std::getenv("FOW_BELIEF_HELPER_AUDIT")!=nullptr;
        Fallback fallback""")
    code = replace(code, "                auto started=now();", """                UpdateStats stats;
                const auto update_cpu=thread_cpu();
                auto started=now();""")
    code = replace(code, "if(fb_observe(&bot->belief,v.c_str(),0.)){", """const bool opponent=bot->belief.started && !bot->belief.pending;
                        if(opponent) stats.largest_parent_count=std::max(stats.largest_parent_count,bot->belief.states.size());
                        const int status=(parallel_update && opponent && bot->belief.states.size()>=4096)
                            ? parallel_observe(&bot->belief,v.c_str(),0.,stats)
                            : fb_observe(&bot->belief,v.c_str(),0.);
                        if(status){""")
    code = replace(code, "double elapsed=now()-started;", "double elapsed=now()-started;\n"
                   "                const auto coordinator_cpu=thread_cpu()-update_cpu;")
    code = replace(code, 'm.set("beliefSeconds",elapsed);', '''m.set("beliefThreads",parallel_update?2:1);
                m.set("beliefHelperBlocks",stats.blocks);m.set("beliefHelperCpu",stats.helper_cpu);
                m.set("beliefParentBoards",stats.largest_parent_count);m.set("beliefMergeSeconds",stats.merge_seconds);
                m.set("beliefCoordinatorCpu",coordinator_cpu);m.set("beliefSeconds",elapsed);''')
    brain.write_text(code)
    # An audit entry point in the same executable calls its two actual enumeration functions.
    probe = (HERE / "probe.cpp").read_text().replace("int main(", "static int belief_replay(")
    probe = probe.rstrip().removesuffix("}") + "    return 0;\n}\n"
    probe = replace(probe, "(parallel?parallel_observe:fb_observe)(&pool,line.c_str(),0.)",
                    "(parallel ? parallel_observe(&pool,line.c_str(),0.,stats) : fb_observe(&pool,line.c_str(),0.))")
    probe = replace(probe, "const auto start=Clock::now();", "UpdateStats stats; const auto start=Clock::now();")
    brain.write_text(replace(code, "int main(int argc,char** argv) {", probe + """
int main(int argc,char** argv) {
    if(argc==5 && std::string(argv[1])=="--belief-replay") return belief_replay(argc-1,argv+1);
"""))
    for name, src in [("brain", brain), ("reserve-contracts", sources / "contracts.cpp")]:
        subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(src), "-o", str(out/name)], check=True)
    return out / "brain"
