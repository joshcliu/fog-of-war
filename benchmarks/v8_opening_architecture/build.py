"""Add two opt-in experiments to a copy of the sealed eight-turn census."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v8_opening_census import build as census
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def generate(plan,src):
    census.generate(plan,src)
    for name in ("memory.inc","decay.inc","forecast.inc"):
        shutil.copyfile(HERE/name,src/name)
    f=src/"search.hpp";s=f.read_text()
    s=replace(s,"    bool terminal=false,fresh=true,expanding=false;",
        "    bool terminal=false,fresh=true,expanding=false,asleep=false; double sleep_value=0.; uint64_t sleep_passes=0;")
    s=replace(s,"    if(node->children.empty())return node->value;\n    double result=0.;",
        "    if(node->asleep)return node->sleep_value;\n    if(node->children.empty())return node->value;\n    double result=0.;")
    s=replace(s,"        node->fresh=false;","        if(node->asleep){++node->sleep_passes;return node->sleep_value;}\n        node->fresh=false;")
    s=replace(s,"if(node->fresh)return;","if(node->fresh || node->asleep)return;")
    s=replace(s,'#include "census.inc"','''const bool use_memory=std::getenv("FOGITOS_PRIVATE_MEMORY") && std::string(std::getenv("FOGITOS_PRIVATE_MEMORY"))=="1";
    const bool use_decay=std::getenv("FOGITOS_RELEVANCE_DECAY") && std::string(std::getenv("FOGITOS_RELEVANCE_DECAY"))=="1";
#include "memory.inc"
#include "decay.inc"
#include "forecast.inc"
#include "census.inc"''')
    s=replace(s,'        generation++;','        if(use_decay)wake_boundaries();\n        generation++;')
    marker='h[me]=history;h[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(board));'
    s=replace(s,marker,marker+'\n            if(use_memory)h[!me]=opponent_identity(board,h[!me]);')
    s=replace(s,'        for(auto& r:roots)reg(r.node);','''        for(auto& r:roots)reg(r.node);
        if(use_memory)for(const auto& w:witnesses)active.push_back(w.opponent);''')
    s=replace(s,'        if(opening_active && branch_policy)window_end=std::min(constructed+4.,deadline-.25);',
        '''        if(opening_active && branch_policy)window_end=std::min(constructed+std::max(0.,4.-memory_seconds),deadline-.25);
        if(use_decay && !rounds)fold_duplicates(history,std::min(deadline,constructed+.040));''')
    s=replace(s,'            m.set("openingSearchElapsed",now()-start);','''            if(opening_active && branch_policy)log_reply_forecast(weighted,weights,choice,m);
            if(use_memory){
                m.set("memoryPool",witnesses.size());m.set("memoryCandidates",memory_candidates);
                m.set("memoryInherited",inherited);m.set("memoryAmbiguous",ambiguous);m.set("memorySeconds",memory_seconds);
            }
            if(use_decay){uint64_t passes=0;for(const auto& n:dormant)passes+=n->sleep_passes;
                m.set("skippedPasses",passes);m.set("folded",folded);m.set("awoken",awoken);m.set("protected",protected_nodes);
                m.set("decayScanned",scanned);m.set("decayDuplicates",duplicates);m.set("decaySeconds",decay_seconds);}
            m.set("openingSearchElapsed",now()-start);''')
    s=replace(s,'                const double restart=now();','''                if(use_decay && !rounds)fold_duplicates(history,window_end);
                const double restart=now();''')
    f.write_text(s)
    f=src/"census.inc";s=f.read_text()
    marker='histories[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(board));'
    f.write_text(replace(s,marker,marker+'\n        if(use_memory)histories[!me]=opponent_identity(board,histories[!me]);'))
    f=src/"brain.cpp";s=f.read_text()
    s=replace(s,'bool empty=false;', 'bool empty=false; std::string previous_forced="-";\n        if(bot)bot->search->memory_random.seed(opt.seed^0x913cc7d9ULL);')
    s=replace(s,'                auto started=now();','''                auto started=now();
                if(bot->search->use_memory){
                    if(seq<=8 && (seq==1 || bot->search->memory_started))
                        bot->search->update_witnesses(actual=="-" ? previous_forced : actual,views,deadline);
                    else {
                        bot->search->witnesses.clear();bot->search->witness_index.clear();
                        bot->search->memory_seconds=0.;bot->search->inherited=bot->search->ambiguous=bot->search->memory_candidates=0;
                    }
                }
                previous_forced=prefix ? forced : "-";''')
    f.write_text(s)

def build(plan,out):
    src=out/"sources";generate(plan,src)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",src,HERE/"contract.cpp","-o",out/"contract"],check=True)
    contract=subprocess.check_output([out/"contract"],text=True).strip()
    digest=census.wide.grid.engine.digest
    return dict(brain=digest(out/"brain"),sources={f.name:digest(f) for f in src.iterdir() if f.is_file()},contracts=contract)
