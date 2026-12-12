"""Stage only the opt-in changes on a hash-pinned copy of the submitted source."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def stage_search(source):
    source = replace(source, "inline void cfr_pass(", '#include "draft.hpp"\ninline void cfr_pass(')
    source = replace(source, "bool update=true,double deadline=infinity) {",
                     "bool update=true,double deadline=infinity,HarvestWrites* writes=nullptr) {")
    source = replace(source, "        node->fresh=false;",
                     "        if(writes){if(node->fresh)writes->fresh.push_back(node.get());}else node->fresh=false;")
    source = replace(source, "auto& info=*entry.info;info.cf_values=entry.utility;", """if(writes){
            if(update)throw std::logic_error("speculative regret update");
            writes->changed.emplace(entry.info,HarvestWrites::Values{std::move(entry.utility),entry.mass});
            continue;
        }
        auto& info=*entry.info;info.cf_values=entry.utility;""")
    start = source.index("    std::vector<Root> harvest(")
    end = source.index("    void construct(", start)
    harvest = source[start:end].replace("Hist actual_history)","Hist actual_history,double end,HarvestWrites* writes=nullptr)")
    harvest = replace(harvest, "if(paper_v2){", "if(paper_v2&&!writes){")
    harvest = harvest.replace("hard_deadline","end")
    harvest = replace(harvest, "false,end);", "false,end,writes);")
    harvest = replace(harvest, "double baseline=dot(info.rm.strategy,info.cf_values);",
                      "double baseline=writes?writes->baseline(info,me,paper_v2):dot(info.rm.strategy,info.cf_values);")
    source = source[:start]+harvest+source[end:]
    group_start = source.index("        groups.clear();std::unordered_map")
    group_end = source.index("        selector=std::make_shared",group_start)
    grouping = source[group_start:group_end].replace("groups.clear();", "std::vector<Group> groups;")
    source = source[:group_start]+"""        groups=full ? std::move(draft->groups) : make_groups(roots);
"""+source[group_end:]
    start = source.index("    void construct(")
    source = source[:start]+"""    std::vector<Group> make_groups(const std::vector<Root>& roots) const {
"""+grouping+"""        return groups;
    }
    CarryDraft prepare(uint64_t gen, Hist history, int target, double end) {
        CarryDraft d;
        d.generation=gen;d.history=history;d.ply=target;d.began=now();
        d.roots=harvest(target,history,end,&d.writes);
        const auto ours=std::count_if(d.roots.begin(),d.roots.end(),[&](const Root& r){
            return r.node->histories[me]==history;
        });
        d.covered=!threat_search && size_t(ours)>=min_worlds;
        if(d.covered){
            d.active.push_back(history);
            uint64_t seen=0;
            std::function<void(const NodePtr&)> walk=[&](const NodePtr& node){
                if((++seen&1023)==0)check_time(end);
                d.active.insert(d.active.end(),node->histories.begin(),node->histories.end());
                if(node->children.empty())return;
                d.registered[node->info->identity]=node->info;
                for(const auto& child:node->children)walk(child);
            };
            for(const auto& r:d.roots)walk(r.node);
            check_time(end);
            d.groups=make_groups(d.roots);
        }
        d.ended=now();
        return d;
    }
"""+source[start:]
    source = replace(source,"void construct(const Pool& belief,Hist history) {", """void construct(const Pool& belief,Hist history,CarryDraft* draft=nullptr) {
        const int current_ply=ply(belief.states.at(0));
        if(draft&&!draft->matches(generation,history,current_ply))draft=nullptr;
        if(draft)draft->writes.commit(infos,me,paper_v2);
        const bool full=draft&&draft->covered;""")
    source = replace(source,"auto next=harvest(ply(belief.states.at(0)),history);",
                     "auto next=draft?std::move(draft->roots):harvest(current_ply,history,hard_deadline);")
    source = replace(source,"        for(auto& r:roots)reg(r.node);","""        if(full){
            if(!picked.empty())throw std::logic_error("covered carry drew fresh worlds");
            infos=std::move(draft->registered);active=std::move(draft->active);
        }else for(auto& r:roots)reg(r.node);""")
    source = replace(source,"bool parallel=true,double deadline=infinity) {",
                     "bool parallel=true,double deadline=infinity,CarryDraft* draft=nullptr) {")
    return replace(source,"construct(belief,history);","construct(belief,history,draft);")


def stage_brain(source):
    source = '#include <future>\n'+source
    source = replace(source,"        bool empty=false;", """        const auto flag=[](const char* key){
            const char* value=std::getenv(key);return value&&std::string(value)=="1";
        };
        const bool overlap=role=="candidate"&&flag("FOW_CARRY_OVERLAP");
        const bool audit=flag("FOW_CARRY_AUDIT");
        std::unordered_set<size_t> enrolled;
        if(auto roster=std::getenv("FOW_CARRY_TURNS")){
            std::istringstream list(roster);size_t turn;while(list>>turn)enrolled.insert(turn);
        }
        bool empty=false;""")
    source = replace(source,'            if(actual!="-"){','            const double entered=now();\n            if(actual!="-"){')
    source = replace(source,"                auto started=now();","""                auto started=now();
                const bool target=enrolled.empty()||enrolled.count(seq);
                std::future<CarryDraft> running;
                std::optional<CarryDraft> draft;
                bool launched=false,used=false,full=false;
                double finish_filter=0.,overlapped=0.,work=0.;
                """)
    source = replace(source,"                    if(!empty){\n                        auto over=", """                    bot->history=bot->recall.append(bot->history,"o:"+v);
                    if(!empty){
                        if(overlap && target && &v==&views.back() && !bot->search->groups.empty()
                            && !bot->belief.states.empty() && now()<deadline){
                            auto tree=bot->search.get();
                            int target_ply=ply(bot->belief.states.front())+int(bot->belief.started&&!bot->belief.pending);
                            running=std::async(std::launch::async,[tree,gen=tree->generation,h=bot->history,target_ply,deadline]{
                                return tree->prepare(gen,h,target_ply,deadline);
                            });
                            launched=true;
                        }
                        auto over=""")
    source = replace(source,'                    bot->history=bot->recall.append(bot->history,"o:"+v);\n                }','''                }
                finish_filter=now();
                if(running.valid()){
                    try{draft=running.get();}catch(const Deadline&){}
                }
                if(draft){
                    work=draft->ended-draft->began;
                    overlapped=std::max(0.,std::min(finish_filter,draft->ended)-draft->began);
                    if(empty || now()>=deadline)draft.reset();
                }''')
    source = replace(source,"                        auto result=bot->search->solve", """                        if(draft&&!draft->matches(bot->search->generation,bot->history,ply(bot->belief.states.front())))draft.reset();
                        used=draft.has_value();full=used&&draft->covered;
                        auto result=bot->search->solve""")
    source = replace(source,"rounds,!rounds,deadline);","rounds,!rounds,deadline,draft?&*draft:nullptr);")
    source = replace(source,'                m.set("beliefSeconds",elapsed);','''                m.set("measuredSeconds",now()-entered);m.set("carryLaunched",int(launched));
                m.set("carryUsed",int(used));m.set("fullCarryUsed",int(full));
                m.set("overlappedSeconds",overlapped);m.set("harvestWorkSeconds",work);
                if(audit && target){
                    auto digest=[](const auto& entries){
                        uint64_t h=1;for(const auto& b:entries)h=h*1099511628211ULL^Hash{}(b);return std::to_string(h);
                    };
                    m.text("activeDigest",digest(bot->belief.states));m.text("reserveDigest",digest(bot->spare->anchor.states));
                    uint64_t h=1;
                    auto word=[&](uint64_t n){h=h*1099511628211ULL^n;};
                    auto real=[&](double x){uint64_t n;std::memcpy(&n,&x,sizeof(n));word(n);};
                    for(const auto& g:bot->search->groups){
                        real(g.alt);real(g.prior);real(g.reach);
                        for(size_t i=0;i<g.roots.size();i++){
                            auto& r=g.roots[i];word(Hash{}(r.node->board));word(r.node->histories[0]);word(r.node->histories[1]);
                            real(r.counter_reach);real(r.opponent_reach);real(r.gift);real(r.sampling_mass);real(g.chance[i]);
                        }
                    }
                    m.text("rootDigest",std::to_string(h));
                }
                m.set("beliefSeconds",elapsed);''')
    return source


def build(base,out):
    src=out/"sources"
    shutil.copytree(base,src)
    shutil.copyfile(HERE/"draft.hpp",src/"draft.hpp")
    for file,stage in (("search.hpp",stage_search),("brain.cpp",stage_brain)):
        path=src/file
        path.write_text(stage(path.read_text()))
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    return out/"brain"

