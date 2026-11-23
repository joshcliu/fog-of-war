from pathlib import Path
from benchmarks.v6_live_forks.controller import replace
HERE=Path(__file__).resolve().parent
def cached(source,threshold=65536):
    body='#include <cstdlib>\n#include <unordered_map>\n'+source
    text=(HERE/"replies.inc").read_text()
    body=replace(body,'extern "C" {',text+'\nextern "C" {')
    a=body.index("        auto add=[&](const State& child")
    b=body.index("            if(sampling){sample.offer(child);return;}",a)
    c=body.index("        for(const auto& s:pool.states) {",b)
    d=body.index("        std::vector<State> committed;",c)
    checks=body[a:b]
    commit="        auto commit=[&](const State& child) {\n"+body[b:c]
    old=body[c:d]
    replacement=commit+checks+"            commit(child);\n        };\n"+f'''        static const bool enabled=[](){{auto p=std::getenv("FOGITOS_GEOMETRY_CACHE");return p && std::string(p)=="1";}}();
        if(enabled && enemy && seconds==0. && pool.states.size()>={threshold}){{
            replay_compatible_moves(pool,evidence,commit);
        }}else{{\n'''+old+"        }\n"
    return body[:a]+replacement+body[d:]
