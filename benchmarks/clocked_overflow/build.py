"""Build an opt-in reference bot and its private fork harness from staged sources."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.overflow_fork.study import replace_once, shared

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent


def build(out):
    src=out/'sources';shutil.copytree(ROOT/'native',src)
    shutil.copyfile(ROOT/'benchmarks/overflow_fork/host.cpp',src/'host.cpp')
    for name in ('controller.hpp','layer.hpp','decision.inc'):
        shutil.copyfile(HERE/name,src/name)
    subprocess.run(['patch','--batch','-p1','-i',str(HERE/'research.patch')],cwd=src,check=True)
    def compile_one(file,target):
        cmd=['g++','-std=c++17','-O3','-pthread',str(src/file),'-o',str(out/target)]
        subprocess.run(cmd,check=True)
    compile_one('obscuro.cpp','obscuro-clock')
    # Only the laboratory binary gets a freezeable clock and a fork hook.
    f=src/'belief.cpp';m='int fb_observe(void* p,const char* view,double seconds) {'
    replace_once(f,m,'static void (*overflow_boundary)(Pool&,CompatibleSample&,size_t)=nullptr;\n'
                 'static void (*overflow_committed)(Pool&,const std::vector<State>&)=nullptr;\n'+m)
    m='if(pool.clock_take)pool.clock_take';replace_once(f,m,'if(overflow_boundary)overflow_boundary(pool,sample,next.size());\n                '+m)
    m='if(sampling)++pool.overflow_updates;'
    replace_once(f,m,'if(sampling && overflow_committed)overflow_committed(pool,committed);\n        '+m)
    replace_once(src/'runtime.hpp','inline double now() { return std::chrono',
                 'inline double fork_paused_seconds=0.;\ninline double now() { return -fork_paused_seconds + std::chrono')
    compile_one('host.cpp','fork-host')
    return {name:shared.sha(out/name) for name in ('obscuro-clock','fork-host')}
