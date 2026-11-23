"""Build both opening allocations from the pinned, submitted v7 sources."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace


def build(base, out):
    src = out/"sources"
    shutil.copytree(base, src)
    search = src/"search.hpp"
    s = replace(search.read_text(), "    bool me;\n    Recall& recall;",
                "    bool d4_opening=false; size_t d4_carried_descendants=0;\n    bool me;\n    Recall& recall;")
    s = replace(s, "            list=actions(node->board);", """            list=actions(node->board);
            if(d4_opening && ply(node->board)==0){
                const auto selected=std::find_if(list.begin(),list.end(),[](const Move& move){return uci(move)=="d2d4";});
                if(selected==list.end())throw std::runtime_error("Missing initial d4");
                const Move committed=*selected;
                list.assign(1,committed);
            }""")
    s = replace(s, '        phase="sample";', '''        d4_carried_descendants=0;
        if(d4_opening && ply(belief.states.at(0))==2){
            for(const auto& root:next)if(root.node->histories[me]==history){
                d4_carried_descendants+=root.node->children.size();
                for(const auto& child:root.node->children)
                    d4_carried_descendants+=child->children.size();
            }
        }
        phase="sample";''')
    search.write_text(s)
    brain = src/"brain.cpp"
    s = replace(brain.read_text(), "        Fallback fallback", '''        const char* split=std::getenv("FOW_D4_ALLOCATION");
        const std::string timing=split?split:"";
        if(!timing.empty() && timing!="early" && timing!="late")throw std::runtime_error("Invalid d4 allocation");
        const bool opening_split=side && role=="candidate" && !timing.empty();
        Fallback fallback''')
    s = replace(s, "                        auto result=bot->search->solve(bot->belief,bot->history,std::min(1.,",
                '''                        bot->search->d4_opening=opening_split && seq<=2 && !prefix;
                        const bool extra=opening_split && !prefix && ((seq==1 && timing=="early") || (seq==2 && timing=="late"));
                        const double allowance=extra?5.:1.;
                        auto result=bot->search->solve(bot->belief,bot->history,std::min(allowance,''')
    s = replace(s,"                        choice=uci(result.first);m=std::move(result.second);",
                '''                        choice=uci(result.first);m=std::move(result.second);
                        if(opening_split && !prefix && seq<=2){
                            m.set("d4Allowance",allowance);
                            m.set("d4CarriedDescendants",bot->search->d4_carried_descendants);
                        }''')
    brain.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(brain),"-o",str(out/"brain")],check=True)
