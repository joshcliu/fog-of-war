// Verify the private-history identities and reversible search frontier independently of scores.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
void require(bool ok){if(!ok)throw std::runtime_error("opening architecture contract");}
int main(){
    initialize();setenv("FOGITOS_PRIVATE_MEMORY","1",1);setenv("FOGITOS_RELEVANCE_DECAY","1",1);
    State start=Pool(true,1).states.front();Recall recall;RNG rng(11);
    std::vector<std::unique_ptr<Evaluator>> evaluators;
    Search s(true,recall,evaluators,rng), other(true,recall,evaluators,rng);
    for(auto* search:{&s,&other})search->update_witnesses("-",{observation(start,true)},infinity);
    State a=::apply(start,parse_move("a2a3")),b=::apply(start,parse_move("h2h3"));
    State aa=::apply(a,parse_move("a7a6")),bb=::apply(b,parse_move("a7a6"));
    require(observation(a,false)==observation(b,false) && observation(aa,false)==observation(bb,false));
    s.update_witnesses("a2a3",{observation(a,true),observation(aa,true)},infinity);
    other.update_witnesses("h2h3",{observation(b,true),observation(bb,true)},infinity);
    Hist h=s.opponent_identity(aa,0);
    auto ref=recall.append(0,"o:"+observation(start,false));
    ref=recall.append(ref,"o:"+observation(a,false));ref=recall.append(ref,"a:a7a6");
    ref=recall.append(ref,"o:"+observation(aa,false));
    require(h==ref && h==other.opponent_identity(bb,0) && !s.witness_index.count(bb));
    require(s.opponent_identity(start,123)==123);
    for(auto& w:s.witnesses)require(observation(w.trail->position,true)==observation(aa,true));
    Search black(false,recall,evaluators,rng);
    black.update_witnesses("-",{observation(start,false),observation(a,false)},infinity);
    require(black.opponent_identity(a,0)!=0);
    auto menu=actions(start);menu.resize(2);
    auto info=std::make_shared<Info>(Identity{true,27},menu);
    info->rm.strategy={1.,0.};
    auto replies=std::make_shared<Info>(Identity{false,11},menu);
    replies->rm.strategy={.5,.5};
    for(int i=0;i<6;++i){
        auto root=std::make_shared<Node>();root->info=info;root->board=start;root->histories[true]=27;
        for(int j=0;j<2;++j){
            auto c=std::make_shared<Node>();c->board=a;c->info=replies;c->value=j?0.:.6;
            for(int k=0;k<2;++k){auto leaf=std::make_shared<Node>();leaf->board=aa;
                leaf->value=j?0.:.6;if(i==5 && j==0 && k==0){leaf->value=-1.;leaf->terminal=true;}
                c->children.push_back(leaf);}
            root->children.push_back(c);
        }
        s.roots.emplace_back(root);
    }
    Vec old;for(auto& r:s.roots)old.push_back(value(r.node,infinity));
    s.fold_duplicates(27,infinity);
    require(s.folded==6 && s.protected_nodes==1 && s.roots.size()==6);
    for(size_t i=0;i<s.roots.size();++i)require(std::abs(old[i]-value(s.roots[i].node,infinity))<1e-12);
    s.wake_boundaries();require(s.awoken==6);
    for(auto& r:s.roots)for(auto& c:r.node->children)require(!c->asleep && c->children.size()==2);
    std::cout<<"passed private memory, shared views, distinct boards, costly reply and reversible depth"<<std::endl;
}
