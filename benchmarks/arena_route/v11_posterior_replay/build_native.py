"""Build in a new scratch directory with the release's original C++ sources."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent

def replace(code, old, new):
    if code.count(old)!=1:
        raise ValueError("Unexpected frozen source at "+old[:70])
    return code.replace(old,new)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("release",type=Path)
    p.add_argument("build",type=Path)
    args=p.parse_args()
    src=args.release.resolve()/"native"
    for name, digest in {
        "belief.cpp":"c2058c638c1efaf77da70110ffde928d7cce682ba8312fd0f195d11692c544a3",
        "search.hpp":"95ac31ab3449db25966da2d56ba365f6f42c5d6c0dc380f115434474e6087f87",
        "policy.hpp":"35a6e70c1a3d1a118c959334c6496a86667be322d2c44bcec0d79fb3d20f97d3",
        "runtime.hpp":"a12666957fc22a9258563d8d06ebb16d6711f20a867e86367e600ddf1a2cfef4",
    }.items():
        if hashlib.sha256((src/name).read_bytes()).hexdigest()!=digest:
            raise ValueError("Unexpected frozen "+name)
    target=args.build.resolve()
    target.mkdir(parents=True,exist_ok=False)
    code=(src/"belief.cpp").read_text()
    code=replace(code,'#include "policy.hpp"','#include "policy.hpp"\n#include "replay_hooks.hpp"')
    code=replace(code,'std::vector<std::vector<float>> refined;',
        '''std::vector<std::vector<float>> local_refined;
            auto& refined = replay_hooks ? replay_hooks->refined : local_refined;''')
    code=replace(code,'if(pool.engine_top&&!pool.engines.empty()){',
        '''if(replay_hooks && replay_hooks->apply) {
                if(refined.size()!=n)throw std::runtime_error("mismatched parent pool");
                pool.engine_last=replay_hooks->refined_count;
            }else if(pool.engine_top&&!pool.engines.empty()){''')
    code=replace(code,'            // The boards a parent leads to', '''            if(replay_hooks && !replay_hooks->apply)
                replay_hooks->select(pool.weights,pool.states.size());
            // The boards a parent leads to''')
    code=replace(code,'                for(auto& e:fit)out.emplace_back(e.second,z[e.first]*scale+floor);',
        '''                if(replay_hooks){
                    const size_t parent=size_t(&s-pool.states.data());
                    auto found=replay_hooks->selected.find(parent);
                    if(found!=replay_hooks->selected.end()){
                        auto& row=found->second;
                        if(!replay_hooks->apply){
                            row.view=observation(s,s.turn);
                            row.prior.assign(z,z+count);
                            for(int i=0;i<count;++i)row.moves.push_back(uci(list[i]));
                        }else if(!row.identity){
                            if(row.prob.size()!=size_t(count))throw std::runtime_error("posterior response width");
                            for(auto& e:fit)out.emplace_back(e.second,w*row.prob[e.first]);
                            return;
                        }
                    }
                }
                for(auto& e:fit)out.emplace_back(e.second,z[e.first]*scale+floor);''')
    (target/"belief.cpp").write_text(code)
    shutil.copy(HERE/"replay_hooks.hpp",target)
    shutil.copy(HERE/"replay.cpp",target)
    subprocess.run([os.environ.get("CXX","c++"),"-O2","-std=c++17","-pthread","-I",str(src),
                    str(target/"replay.cpp"),"-o",str(target/"replay")],check=True)

if __name__=="__main__":
    main()
