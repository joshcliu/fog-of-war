"""Apply experimental policies to a copy of the submitted v6 worker."""
import shutil
import subprocess
from pathlib import Path

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def build(plan, out):
    src = out / "sources"
    shutil.copytree((ROOT / plan["reserveBrain"]).parent / "sources", src)
    shutil.copyfile(HERE / "frontier.hpp", src / "frontier.hpp")
    belief = src / "belief.cpp"
    body = replace(belief.read_text(), "bool survived(", """
bool transfer_flag(const char* name) {
    const char* value=std::getenv(name);
    return value && std::string(value)=="1";
}
const bool frontier_enabled=transfer_flag("FOGITOS_V6_FRONTIER");
const bool idle_enabled=transfer_flag("FOGITOS_V6_IDLE");
const bool relax_enabled=transfer_flag("FOGITOS_V6_RELAX_SURVIVAL");
uint64_t relaxed_survivors=0;
bool survived(""")
    # Restrict the ablation to belief admission. Search terminal rules stay intact.
    end="template<class Emit> void moves"
    body=replace(body,end,"""bool belief_survived(const State& s,bool mover) {
    if(survived(s,mover))return true;
    if(relax_enabled && (s.pieces[5]&s.colors[mover]) && (s.pieces[5]&s.colors[!mover])){
        ++relaxed_survivors;return true;
    }
    return false;
}

"""+end)
    belief.write_text(replace(body,"check&&!survived(child,mover)","check&&!belief_survived(child,mover)"))
    deep=src/"deep.hpp"
    deep.write_text(deep.read_text().replace("survived(","belief_survived("))
    search=src/"search.hpp"
    body=replace(search.read_text(),"class Search {",'#include "frontier.hpp"\nclass Search {\n    ExchangeFrontier frontier;')
    body=replace(body,"bool expand(const NodePtr& node,Evaluator& evaluator)", "bool expand(const NodePtr& node,Evaluator& evaluator,const NodePtr& root)")
    body=replace(body,"node->info=entry->second;node->value=children[best]->value;",
        "if(frontier_enabled)frontier.offer(root,node->board,list,children,sign,sign*children[best]->value);\n            node->info=entry->second;node->value=children[best]->value;")
    body=replace(body,'phase="harvest";','if(frontier_enabled)frontier=ExchangeFrontier{};\n        phase="harvest";')
    body=replace(body,"expand(r.node,*evaluators[0])","expand(r.node,*evaluators[0],r.node)")
    body=replace(body,"NodePtr node;bool biased=false;","NodePtr node,root;bool biased=false,redirected=false;")
    body=replace(body,"node=g.roots[draw(g.chance,random)].node;", "node=g.roots[draw(g.chance,random)].node;root=node;")
    body=replace(body,"if(node->terminal||node->expanding)return;", "if(node->terminal||node->expanding)return;\n            if(frontier_enabled)redirected=frontier.select(root,node);")
    body=replace(body,"if(expand(node,evaluator)&&biased){","""bool expanded=expand(node,evaluator,root);
        if(expanded&&redirected){std::lock_guard<std::mutex> guard(mutex);++frontier.completed;}
        if(expanded&&biased){""")
    body=replace(body,'m.set("recallEntries",recall.links.size());','''m.set("recallEntries",recall.links.size());
        m.set("exchangeOffers",frontier.offers);m.set("exchangeSlots",frontier.slots);
        m.set("exchangeRedirects",frontier.redirects);m.set("exchangeCompleted",frontier.completed);''')
    search.write_text(body)
    reserve=src/"reserve.hpp"
    body=replace(reserve.read_text(),"double last_seconds=0.;","""double last_seconds=0., idle_seconds=0.;
    size_t idle_opportunities=0,idle_calls=0,idle_recovered=0;
    double idle_end(double start,double bank,double normal_end)const{
        return std::min(normal_end+2.,start+bank-1.25);
    }""")
    body=replace(body,"const double deadline=start+", "double deadline=start+")
    body=replace(body,"if(!boards.empty()){","""const bool pending=!cursor.path.empty() || cursor.roots_seen<anchor.states.size();
        double extra_end=idle_end(start,bank,deadline);
        if(boards.empty() && pending && now()>=deadline && extra_end>now()){
            ++idle_opportunities;
            if(idle_enabled){
                ++idle_calls;
                double before=now();
                boards=cursor.find(anchor,*this,extra_end,1);
                idle_seconds+=now()-before;
                if(!boards.empty())++idle_recovered;
                // Normal widening has no extra allowance after an idle rescue.
            }
        }
        if(!boards.empty()){""")
    reserve.write_text(body)
    brain=src/"brain.cpp"
    brain.write_text(replace(brain.read_text(),'m.set("seq",seq);','''m.flag("frontierOn",frontier_enabled);m.flag("idleOn",idle_enabled);m.flag("relaxOn",relax_enabled);
            m.set("terminalCheckBypasses",relaxed_survivors);
            if(bot && bot->spare){
                m.set("idleOpportunities",bot->spare->idle_opportunities);m.set("idleCalls",bot->spare->idle_calls);
                m.set("idleRecovered",bot->spare->idle_recovered);m.set("idleSeconds",bot->spare->idle_seconds);
            }
            m.set("seq",seq);'''))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
