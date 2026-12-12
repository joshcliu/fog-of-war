"""Build a v6 worker that can prepare carried-board geometry after the first valid child."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_filter_witness.build import instrument
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent


def build(base,out):
    src=out/"sources";shutil.copytree(base,src)
    instrument(src)
    belief=src/"belief.cpp"
    code=replace(belief.read_text(),"    State board{};\n    void accept", "    State board{};\n    std::function<void(const State&)> on_first;\n    void accept")
    code=replace(code,"candidate=index;board=child;first=Clock::now();","candidate=index;board=child;first=Clock::now();if(on_first)on_first(child);")
    belief.write_text("#include <functional>\n"+code)
    shutil.copyfile(HERE/"geometry.hpp",src/"geometry.hpp")
    path=src/"search.hpp"
    code="#include <memory_resource>\n"+replace(path.read_text(),"class Search {",'#include "geometry.hpp"\nclass Search {')
    code=replace(code,"    CarryDraft prepare(",(HERE/"prepare.inc").read_text()+"\n    CarryDraft prepare(")
    code=replace(code,"bool expand(const NodePtr& node,Evaluator& evaluator)", "bool expand(const NodePtr& node,Evaluator& evaluator,const GeometryRow* row=nullptr)")
    code=replace(code,"            list=actions(node->board);","""            if(row){
                list.reserve(row->count);
                for(size_t i=0;i<row->count;i++)list.push_back(row->moves[i].move);
            }else list=actions(node->board);""")
    code=replace(code,"                for(auto move:list){\n                    State board=::apply(node->board,move);", """                for(size_t i=0;i<list.size();i++){
                    auto move=list[i];
                    State board=row?row->moves[i].child : ::apply(node->board,move);""")
    code=replace(code,'for(bool side:{false,true})histories[side]=recall.append(histories[side],"o:"+observation(board,side));',"""for(bool side:{false,true}){
                        auto view=row ? std::string(row->moves[i].views[side].data(),64) : observation(board,side);
                        histories[side]=recall.append(histories[side],"o:"+view);
                    }""")
    code=replace(code,"for(auto& r:roots)expand(r.node,*evaluators[0]);","""for(auto& r:roots){
            auto* row=geometry ? geometry->lookup(r.node->board) : nullptr;
            if(expand(r.node,*evaluators[0],row) && row){++geometry->hits;geometry->children_used+=row->count;}
        }""")
    path.write_text(code)
    # Record only the actual primary scorer sequence; no worker owns a second scorer.
    path=src/"runtime.hpp";code=path.read_text()
    code=replace(code,"    uint64_t calls=0,castle_fallbacks=0;", """    bool audit_order=false;
    uint64_t order_receipt=1;
    uint64_t calls=0,castle_fallbacks=0;""")
    code=replace(code,"            }return scores;", """            }
            if(audit_order){
                auto mix=[&](uint64_t v){order_receipt=(order_receipt^v)*1099511628211ULL;};
                for(unsigned char c:fen)mix(c);
                mix(multipv);
                for(const auto& [action,value]:scores){
                    for(unsigned char c:action)mix(c);
                    uint64_t v;std::memcpy(&v,&value,sizeof(v));mix(v);
                }
            }
            return scores;""")
    path.write_text(code)
    path=src/"brain.cpp";code=path.read_text()
    code=replace(code,'flag("FOW_CARRY_OVERLAP")','flag("FOW_WITNESS_GEOMETRY")')
    code=replace(code,"        std::unordered_set<size_t> enrolled;", """        if(bot)bot->evaluators.front()->audit_order=audit;
        std::unordered_set<size_t> enrolled;""")
    code=replace(code,"std::future<CarryDraft> running;\n                std::optional<CarryDraft> draft;", """std::atomic<bool> closed{false};
                std::future<std::unique_ptr<TurnGeometry>> running;
                std::unique_ptr<TurnGeometry> draft;
                size_t completed=0, consumed=0, children_used=0;bool capped=false,worker_error=false;""")
    left=code.index("                        if(overlap && target")
    right=code.index("                        auto over=",left)
    code=code[:left]+"""                        WitnessProbe probe;
                        const bool enabled=overlap && target && &v==&views.back()
                            && !bot->search->groups.empty() && now()<deadline;
                        if(enabled){
                            probe.on_first=[&](const State& w){
                                auto* tree=bot->search.get();const auto h=bot->history;
                                try{
                                    running=std::async(std::launch::async,[tree,h,depth=ply(w),deadline,&closed]{
                                        return tree->prepare_geometry(h,depth,deadline,closed);
                                    });
                                    launched=true;
                                }catch(const std::system_error&){worker_error=true;}
                            };
                        }
"""+code[right:]
    code=replace(code,"fb_observe(&bot->belief,v.c_str(),0.)","fb_observe(&bot->belief,v.c_str(),0.,enabled?&probe:nullptr)")
    code=replace(code,"                finish_filter=now();","                finish_filter=now();closed.store(true);")
    code=replace(code,"try{draft=running.get();}catch(const Deadline&){}","try{draft=running.get();}catch(const std::exception&){worker_error=true;}")
    code=replace(code,"                    work=draft->ended-draft->began;","                    completed=draft->rows.size();capped=draft->capped;work=draft->ended-draft->began;")
    code=replace(code,"if(draft&&!draft->matches(bot->search->generation,bot->history,ply(bot->belief.states.front())))draft.reset();",
                 "if(draft && (draft->generation!=bot->search->generation || draft->history!=bot->history || draft->ply!=ply(bot->belief.states.front())))draft.reset();")
    code=replace(code,"used=draft.has_value();full=used&&draft->covered;", "bot->search->geometry=draft.get();")
    code=replace(code,"rounds,!rounds,deadline,draft?&*draft:nullptr);", "rounds,!rounds,deadline);")
    code=replace(code,"                if(prefix){","""                bot->search->geometry=nullptr;
                if(draft){consumed=draft->hits;children_used=draft->children_used;used=consumed>0;}
                draft.reset(); // Charge release of the whole private arena to this turn.
                m.set("geometryReady",completed);m.set("geometryUsed",consumed);m.set("geometryChildren",children_used);
                m.flag("geometryCapped",capped);m.flag("geometryError",worker_error);
                if(audit)m.text("uciReceipt",std::to_string(bot->evaluators.front()->order_receipt));
                if(prefix){""")
    path.write_text(code)
    exe=out/"brain"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",path,"-o",exe],check=True)
    return exe

