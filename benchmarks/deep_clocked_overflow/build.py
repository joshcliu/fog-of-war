"""Apply the deep scheduling overlay to the original pinned clocked sources."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.overflow_fork.study import replace_once, shared

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CLOCK = ROOT / 'benchmarks/clocked_overflow'


def build(out):
    src = out / 'sources'
    shutil.copytree(ROOT / 'native', src)
    shutil.copyfile(ROOT/'benchmarks/overflow_fork/host.cpp', src/'host.cpp')
    for name in ('controller.hpp', 'layer.hpp', 'decision.inc'):
        shutil.copyfile(CLOCK/name, src/name)
    subprocess.run(['patch', '--batch', '-p1', '-i', str(CLOCK/'research.patch')], cwd=src, check=True)
    for name in ('deep.hpp', 'schedule.inc'):
        shutil.copyfile(HERE/name, src/name)
    replace_once(src/'adaptive.hpp', '#include "controller.hpp"', '#include "controller.hpp"\n#include "deep.hpp"')
    replace_once(src/'adaptive.hpp', 'bool clock_belief=false;', 'bool clock_belief=false,deep_first=false;')
    replace_once(src/'adaptive.hpp', 'std::unique_ptr<ClockTracker> clock_tracker;',
                 'std::unique_ptr<DeepFirst> deep_cursor;\n    std::unique_ptr<ClockTracker> clock_tracker;')
    mark='else if(flag=="--clock-belief")'
    replace_once(src/'obscuro.cpp', mark, 'else if(flag=="--deep-first")options.deep_first=true;\n            '+mark)
    mark='if(options.clock_belief&&(options.adaptive'
    replace_once(src/'obscuro.cpp',mark,'if(options.deep_first&&!options.clock_belief)throw std::runtime_error("--deep-first requires --clock-belief");\n        '+mark)
    mark='clock_tracker->advance(belief,ref+allow,clock_test_steps);'
    replace_once(src/'decision.inc', mark, '#include "schedule.inc"\n    '+mark)
    mark='last_metrics.text("clockPolicy"'
    replace_once(src/'decision.inc', mark, '''last_metrics.set("deepAttempt",deep_attempt);last_metrics.set("deepFound",deep_found);
    last_metrics.set("deepSearched",deep_found && pending && ready);last_metrics.set("deepSeconds",deep_elapsed);
    '''+mark)
    def compile_one(unit, name):
        subprocess.run(['g++','-std=c++17','-O3','-pthread',str(src/unit),'-o',str(out/name)],check=True)
    compile_one('obscuro.cpp','obscuro-clock')
    # The two continuations inherit the exact same in-memory agents at overflow.
    mark='actor.restored_bank=bank;'
    replace_once(src/'host.cpp',mark,'actor.options.deep_first=(clocked==2);\n        '+mark)
    f=src/'belief.cpp';mark='int fb_observe(void* p,const char* view,double seconds) {'
    replace_once(f,mark,'static void (*overflow_boundary)(Pool&,CompatibleSample&,size_t)=nullptr;\n'
                 'static void (*overflow_committed)(Pool&,const std::vector<State>&)=nullptr;\n'+mark)
    mark='if(pool.clock_take)pool.clock_take'
    replace_once(f,mark,'if(overflow_boundary)overflow_boundary(pool,sample,next.size());\n                '+mark)
    mark='if(sampling)++pool.overflow_updates;'
    replace_once(f,mark,'if(sampling && overflow_committed)overflow_committed(pool,committed);\n        '+mark)
    replace_once(src/'runtime.hpp','inline double now() { return std::chrono',
                 'inline double fork_paused_seconds=0.;\ninline double now() { return -fork_paused_seconds + std::chrono')
    compile_one('host.cpp','fork-host')
    return {name:shared.sha(out/name) for name in ('obscuro-clock','fork-host')}
