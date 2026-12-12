"""Install the opt-in transition reuse prototype into an extracted frozen RC12c tree."""
from hashlib import sha256
from pathlib import Path
import shutil


def install(package):
    native=Path(package)/"native"
    path=native/"search.hpp"
    if sha256(path.read_bytes()).hexdigest()!="95ac31ab3449db25966da2d56ba365f6f42c5d6c0dc380f115434474e6087f87":
        raise ValueError("Expected exact frozen RC12c search")
    src=path.read_text()
    def swap(before,after):
        nonlocal src
        if src.count(before)!=1:raise ValueError("Unexpected source for "+before[:64])
        src=src.replace(before,after)
    swap("        auto [it,inserted]=links.emplace(Key{parent,digest(event)},next);",
         """        return append_digest(parent,digest(event));
    }
    Hist append_digest(Hist parent,uint64_t event) {
        auto [it,inserted]=links.emplace(Key{parent,event},next);""")
    swap("inline double value_visit(", '#include "transitions.hpp"\ninline double value_visit(')
    swap("    WeightedRoots weighted_roots(bool gadget) const {",
         "    CarryTransitions transitions;\n    WeightedRoots weighted_roots(bool gadget) const {")
    swap("        phase=\"harvest\";", """        const char* reuse_flag=std::getenv("FOW_CARRY_TRANSITIONS");
        transitions.enabled=reuse_flag && std::strcmp(reuse_flag,"1")==0;
        transitions.rotate(ply(belief.states.at(0)));
        phase="harvest";""")
    swap("        dropped_on=dropped_off=0;",
         "        if(weighted_now && weight_pool)transitions.before_cap(candidates,actual_history,me,weight_selected);\n        dropped_on=dropped_off=0;")
    swap("            Root root(leaf(board,h));root.fresh=true;root.sampling_mass=weighted_now?1.:selected.mass;",
         "            Root root(leaf(board,h));root.fresh=true;root.sampling_mass=weighted_now?1.:selected.mass;\n            if(weighted_now)transitions.authorize(root.node);")
    swap("            list=actions(node->board);", """            const auto* cached=transitions.get(node.get());
            if(!cached)list=actions(node->board);""")
    swap("            for(auto move:list){\n                State board=::apply(node->board,move);",
         """            if(cached){
                list.reserve(cached->count);boards.reserve(cached->count);
                for(size_t i=0;i<cached->count;++i){
                    const auto& edge=transitions.old.edges[cached->first+i];
                    list.push_back(edge.move);boards.push_back(edge.child);
                }
            }else for(auto move:list){
                State board=::apply(node->board,move);""")
    begin="                    histories[node->board.turn]=recall.append(histories[node->board.turn],events[child_index][0]);"
    end="                    for(bool side:{false,true})histories[side]=recall.append(histories[side],events[child_index][side?2:1]);"
    swap(begin+"\n"+end,"""                    if(cached){
                        const auto& keys=transitions.old.edges[cached->first+child_index].events;
                        histories[node->board.turn]=recall.append_digest(histories[node->board.turn],keys[0]);
                        for(bool side:{false,true})histories[side]=recall.append_digest(histories[side],keys[side?2:1]);
                    }else{
    """+begin+"\n    "+end+"\n                    }")
    swap("            ns_publish.fetch_add(nanos(now()-t3),std::memory_order_relaxed);return true;",
         """            if(cached){++transitions.hits;transitions.reused_edges+=cached->count;}
            else transitions.remember(node->board,list,boards,events);
            ns_publish.fetch_add(nanos(now()-t3),std::memory_order_relaxed);return true;""")
    swap("            node->fresh=true;node->children=std::move(children);node->expanding=false;expansions++;\n        }\n        batch=",
         """            node->fresh=true;node->children=std::move(children);node->expanding=false;expansions++;
            transitions.remember(node->board,item.list,item.boards,item.events);
        }
        batch=""")
    swap("        actual=infos.at({me,history});", "        transitions.finish_roots();\n        actual=infos.at({me,history});")
    swap('Metrics m;m.text("implementation","cpp");','''Metrics m;m.text("implementation","cpp");
        if(transitions.enabled){
            m.set("transitionCandidates",transitions.eligible);m.set("transitionStored",transitions.stored);
            m.set("transitionOverflow",transitions.overflow);m.set("transitionHits",transitions.hits);
            m.set("transitionReusedEdges",transitions.reused_edges);
        }''')
    shutil.copyfile(Path(__file__).with_name("transitions.hpp"),native/"transitions.hpp")
    path.write_text(src)


if __name__=="__main__":
    import sys
    install(sys.argv[1])
