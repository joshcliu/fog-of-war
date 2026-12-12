#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
#include <iostream>

using namespace obscuro;

struct Result {
    std::unordered_map<State,std::pair<double,size_t>,Hash> draw;
    uint64_t hash;
    double outside;
};

static Result exercise(int mode){
    Recall recall;
    RNG solver(mode==1?721:999);  // unrelated solver consumption must not select our roster
    std::vector<std::unique_ptr<Evaluator>> engines;
    engines.push_back(std::make_unique<Evaluator>("",true));
    Search search(true,recall,engines,solver,128);
    search.posterior_mode=mode;
    search.posterior_seed=718263;
    search.weight_roots=128;search.weight_top=96;search.weight_hybrid=true;search.roots_off_cap=256;

    Pool pool(true,4000);
    State initial=pool.states.front();
    pool.states.clear();
    // Vary an unseen black back-rank arrangement without changing White's opening view/actions.
    const std::string black="bbknnqrr";
    std::string pieces=black;
    for(size_t i=0;i<180;++i){
        pool.states.push_back(from_fen(pieces+"/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w - - 0 1"));
        pool.weights.push_back(float(180-i)/(180*181/2));
        assert(observation(pool.states.back(),true)==observation(pool.states.front(),true));
        std::next_permutation(pieces.begin(),pieces.end());
    }
    Hist mine=recall.append(0,"actual");
    search.construct(pool,mine);
    assert(search.weight_selected.size()==128&&search.roots.size()==128);
    for(size_t i=0;i<96;++i)assert(search.weight_selected.count(pool.states[i]));
    const auto first_draw=search.weight_selected;
    const uint64_t initial_hash=search.posterior_roster_hash;
    const Hist good=recall.append(0,"shared-enemy-history"),bad=recall.append(0,"unmatched-enemy-history");
    const Hist other=recall.append(0,"counterfactual-my-history");
    auto trail=std::make_shared<Trail>(Trail{initial,nullptr,0});
    search.infos.clear();
    auto make=[&](const State& board,Hist enemy,Hist own){
        return Root(search.leaf(board,{enemy,own},trail));
    };
    std::vector<Root> candidates;
    auto own=make(pool.states[0],good,mine);
    assert(search.expand(own.node,*engines.front()));
    own.node->info->rm.q.front()=999.;
    own.node->children.back()->value=33.;
    own.counter_reach=.75;own.alternate=-.4;own.like=1.2;
    candidates.push_back(own);
    auto twin=make(pool.states[0],bad,mine);twin.like=.9;candidates.push_back(twin);
    auto own2=make(pool.states[1],good,mine);own2.counter_reach=.25;candidates.push_back(own2);
    auto outside=make(pool.states[0],good,other);outside.counter_reach=2.;candidates.push_back(outside);
    candidates.push_back(make(pool.states[3],bad,other));
    auto missing=std::find_if(pool.states.begin(),pool.states.end(),[&](auto& s){return !first_draw.count(s);});
    assert(missing!=pool.states.end());
    candidates.push_back(make(*missing,good,mine));
    auto kept=search.posterior_harvest(std::move(candidates),mine);
    assert(first_draw==search.weight_selected);
    assert(search.posterior_duplicates==1&&search.weight_dropped==1);
    assert(kept.size()==3&&search.posterior_overlap==2&&search.posterior_expanded_overlap==1);
    assert(search.posterior_reused==size_t(mode==1));
    assert(kept[0].node->histories==own.node->histories&&kept[0].alternate==own.alternate);
    assert(kept[0].node->trail->previous==trail&&kept[2].node->trail->previous==trail);
    if(mode==1){
        assert(kept[0].node==own.node&&kept[0].node->info->rm.q.front()==999.);
        assert(kept[2].node==outside.node);
    }else{
        assert(kept[0].node!=own.node&&kept[0].node->children.empty()&&!kept[0].node->info);
        assert(kept[2].node!=outside.node);
        search.infos.clear();
        assert(search.expand(kept[0].node,*engines.front()));
        assert(kept[0].node->info!=own.node->info&&kept[0].node->info->rm.q.front()==0.);
        assert(kept[0].node->children.back()->value!=33.);
    }
    // All selected boards other than the two overlaps have singleton opponent groups.
    search.groups.clear();search.groups.emplace_back();
    search.groups[0].roots=kept;
    search.groups[0].chance.resize(3);
    for(auto& entry:first_draw){
        if(entry.second.second<2)continue;
        search.groups.emplace_back();
        Root r=make(entry.first,recall.append(0,to_fen(entry.first)),mine);
        r.mass=entry.second.first;
        search.groups.back().roots.push_back(r);
        search.groups.back().chance.resize(1);
    }
    search.posterior_set_priors(mine);
    assert(search.posterior_roster_hash==initial_hash);
    assert(search.posterior_error<1e-12);
    const double off_chance=search.groups.front().chance[2];
    assert(std::abs(off_chance-2./3.)<1e-12);
    search.groups.clear();search.roots.clear();search.infos.clear();
    Pool singleton(true,4000);
    search.construct(singleton,mine);
    assert(search.weight_selected.size()==1&&search.roots.size()==1&&search.roots.front().mass==1.);
    return {first_draw,initial_hash,off_chance};
}

int main(){
    initialize();
    const auto warm=exercise(1),cold=exercise(2);
    assert(warm.draw==cold.draw&&warm.hash==cold.hash&&warm.outside==cold.outside);
    std::cout<<"posterior roots: 96 guaranteed + 32 priority; matched roster, mass, opponent groups, "
                "repetition trail, warm strategy retention, cold strategy reset and singleton passed\n";
}
