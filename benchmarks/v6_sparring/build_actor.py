"""Build a private research copy of the v6 worker with an optional response actor."""
import shutil
import subprocess
from pathlib import Path

from benchmarks.v6_live_forks.controller import replace


def build(base, out):
    src=out/"sources"
    shutil.copytree(base,src)
    shutil.copy(Path(__file__).with_name("actor.hpp"),src/"actor.hpp")
    main=src/"brain.cpp"
    s=replace(main.read_text(),'#include "adaptive.hpp"','#include "adaptive.hpp"\n#include "actor.hpp"')
    s=replace(s,"Fallback fallback(side,opt.seed);",'''sparring::Actor response;
        if(role=="candidate")response.load(std::getenv("FOW_RESEARCH_RESPONSE_ACTOR"),opt.seed);
        Fallback fallback(side,opt.seed);''')
    s=replace(s,"choice=uci(result.first);m=std::move(result.second);",'''m=std::move(result.second);
                        Move decision=result.first;
                        if(!prefix && response.enabled)
                            decision=response.choose(*bot,decision,m,deadline);
                        choice=uci(decision);''')
    main.write_text(s)
    for name,source in (("native",base/"brain.cpp"),("actor",main)):
        subprocess.run(["c++","-O3","-std=c++17","-pthread",source,"-o",out/name],check=True)
