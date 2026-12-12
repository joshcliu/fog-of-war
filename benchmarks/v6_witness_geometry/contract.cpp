#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;

int main() {
    initialize();Options opt;opt.paper_v2=opt.deep_reserve=true;
    opt.worlds=1;opt.rounds=4;opt.parallel=false;
    Agent bot(true,opt,true);
    bot.observe(observation(bot.belief.states.front(),true));bot.choose(180.);
    auto& tree=*bot.search;
    const auto gen=tree.generation;const auto histories=bot.recall.links.size();
    NodePtr leaf;
    auto visit=[&](auto&& self,const NodePtr& n)->void{
        if(leaf || n->terminal)return;
        if(n->children.empty()){leaf=n;return;}
        for(const auto& c:n->children)self(self,c);
    };
    for(const auto& r:tree.roots)visit(visit,r.node);
    assert(leaf);std::atomic<bool> stop{true};
    Hist h=leaf->histories[tree.me];int target=ply(leaf->board);
    assert(!tree.prepare_geometry(h,target,infinity,stop));
    stop.store(false);
    auto draft=tree.prepare_geometry(h,target,infinity,stop);
    assert(draft && draft->lookup(leaf->board));
    size_t checked=0;
    for(const auto& entry:draft->rows){
        const auto moves=actions(entry.first);
        const auto row=entry.second;
        assert(row.count==moves.size());
        for(size_t i=0;i<moves.size();i++){
            auto expected=::apply(entry.first,moves[i]);
            assert(uci(moves[i])==uci(row.moves[i].move) && expected==row.moves[i].child);
            for(bool side:{false,true})assert(std::string(row.moves[i].views[side].data(),64)==observation(expected,side));
            ++checked;
        }
    }
    draft.reset();
    assert(gen==tree.generation && histories==bot.recall.links.size() && leaf->children.empty());
    for(const auto& e:bot.evaluators)assert(!e->calls);
    std::cout<<"Discard preserved solver, recall and evaluators; verified "<<checked<<" complete move/child/both-view records.\n";
}
