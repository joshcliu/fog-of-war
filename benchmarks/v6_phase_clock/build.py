"""Stage the two timing changes on the hash-pinned submitted v6 sources."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace


def build(base, out):
    src = out / "sources"
    shutil.copytree(base, src)
    brain = src / "brain.cpp"
    source = replace(brain.read_text(), "        Fallback fallback", """        auto enabled=[](const char* name) {
            const char* value=std::getenv(name);
            return value && std::string(value)=="1";
        };
        const bool sliced=role=="candidate" && enabled("FOW_PHASE_BELIEF");
        const bool decay=role=="candidate" && enabled("FOW_PHASE_OPENING");
        const bool audit=sliced && enabled("FOW_PHASE_DIGEST");
        Fallback fallback""")
    source = replace(source, "                double elapsed=now()-started;", r'''                bool current_turn=true;
                if(sliced){
                    Metrics ready;
                    ready.text("phase","beliefReady");
                    ready.set("seq",seq);
                    ready.set("positions",bot->belief.states.size());
                    ready.flag("empty",empty);
                    if(audit){
                        uint64_t hash=1;
                        for(const auto& state:bot->belief.states) hash=hash*1099511628211ULL ^ Hash{}(state);
                        ready.text("digest",std::to_string(hash));
                    }
                    std::cout<<ready.json()<<std::endl;
                    std::string grant;
                    if(!std::getline(std::cin,grant))return 0;
                    if(grant=="skip "+std::to_string(seq))current_turn=false;
                    else if(grant!="go "+std::to_string(seq))throw std::runtime_error("invalid phase grant");
                }
                const double opening_fraction=std::clamp((21.-double(seq))/20.,0.,1.);
                const double bank_fraction=std::clamp((bank-20.)/40.,0.,1.);
                const double target=decay?1.+3.*opening_fraction*bank_fraction:1.;
                double elapsed=now()-started;''')
    source = replace(source, "if(!empty && now()<deadline){", "if(current_turn && !empty && now()<deadline){")
    source = replace(source, "std::min(1.,std::max(.01,(bank-elapsed-.5)/2))",
                     "std::min(target,std::max(.01,(bank-elapsed-.5)/2))")
    source = replace(source, 'm.set("beliefSeconds",elapsed);',
                     'm.set("refinementCeiling",target);m.set("beliefSeconds",elapsed);')
    brain.write_text(source)
    binary = out / "brain"
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(brain), "-o", str(binary)], check=True)
    return binary
