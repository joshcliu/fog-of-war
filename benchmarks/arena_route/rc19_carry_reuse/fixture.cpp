#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
#include <iostream>

using namespace obscuro;

// The old line has twice reached the child Nf3. A new root of the same board has a fresh trail.
static NodePtr exercise(bool enabled, size_t& edge_count) {
    Recall recall;
    RNG rng(41);
    std::vector<std::unique_ptr<Evaluator>> evaluators;
    evaluators.push_back(std::make_unique<Evaluator>("",true));
    Search search(true,recall,evaluators,rng);
    auto& cache=search.transitions;cache.enabled=enabled;
    std::array<Hist,2> old_hist{recall.append(0,"old-opponent"),recall.append(0,"my-current-view")};
    State initial=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    State pos=::apply(initial,parse_move("g1f3"));
    std::shared_ptr<const Trail> trail;
    for(const char* text:{"g8f6","f3g1","f6g8","g1f3","g8f6","f3g1","f6g8"}){
        trail=std::make_shared<Trail>(Trail{pos,trail,trail?trail->depth+1:0});
        pos=::apply(pos,parse_move(text));
    }
    auto old=search.leaf(pos,old_hist,trail);
    cache.rotate(ply(pos)-2);
    assert(!old->terminal && search.expand(old,*evaluators.front()));
    size_t knight=0;
    while(uci(old->info->actions.at(knight))!="g1f3")++knight;
    assert(old->children[knight]->terminal);
    old->info->rm.q[0]=401.;
    old->children.back()->value=771.;
    cache.rotate(ply(pos));
    std::unordered_set<State,Hash> selected{pos};
    cache.before_cap({Root(old)},old_hist[true],true,selected);
    std::array<Hist,2> fresh_hist{recall.append(0,"fresh-new-opponent"),old_hist[true]};
    auto fresh=search.leaf(pos,fresh_hist);
    auto other=search.leaf(pos,old_hist);
    assert(!cache.get(other.get()));
    if(enabled){
        for(int field=0;field<5;++field){
            auto altered=pos;
            if(field==0)++altered.halfmove;
            if(field==1)++altered.fullmove;
            if(field==2)altered.rights=0;
            if(field==3)altered.ep=20;
            if(field==4)altered.promoted=1;
            assert(!cache.old.parents.count(altered));
        }
        assert(!cache.get(fresh.get()));
    }
    cache.authorize(fresh);
    assert(bool(cache.get(fresh.get()))==enabled);
    assert(!cache.get(other.get()));
    search.infos.clear();
    assert(search.expand(fresh,*evaluators.front()));
    assert(!fresh->children[knight]->terminal);
    assert(fresh->info!=old->info && fresh->info->rm.q[0]==0.);
    assert(fresh->children.back()->value!=771.);
    assert(fresh->children[knight]->histories[false]!=old->children[knight]->histories[false]);
    assert(fresh->children[knight]->histories[true]==old->children[knight]->histories[true]);
    edge_count=cache.reused_edges;
    cache.finish_roots();
    assert(!cache.get(fresh.get()));
    return fresh;
}

int main() {
    initialize();
    size_t cold_edges=0,used_edges=0;
    auto cold=exercise(false,cold_edges),hot=exercise(true,used_edges);
    assert(cold_edges==0 && used_edges==hot->children.size() && used_edges>0);
    assert(cold->children.size()==hot->children.size());
    assert(cold->info->rm.strategy==hot->info->rm.strategy);
    for(size_t i=0;i<hot->children.size();++i){
        const auto& a=*cold->children[i];const auto& b=*hot->children[i];
        assert(uci(cold->info->actions[i])==uci(hot->info->actions[i]));
        assert(a.board==b.board && a.histories==b.histories && a.terminal==b.terminal && a.value==b.value);
        assert(a.trail->depth==b.trail->depth && a.trail->position==b.trail->position);
    }
    std::cout<<"Same full successor states, private identities, terminality, and values on "<<used_edges<<" edges\n";
}
