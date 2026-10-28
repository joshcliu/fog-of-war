#include "belief.cpp"
#include "knowledge.hpp"
#include "unique_sampler.hpp"
#include <set>
using namespace obscuro;
void require(bool b,const char* message){if(!b)throw std::runtime_error(message);}
int main(){initialize();try{
    Pool initial(true,1000);std::vector<State> states;
    for(auto m:actions(initial.states[0]))states.push_back(::apply(initial.states[0],m));
    StateWeights posterior;posterior[states[0]]=1.;
    for(uint64_t seed=1;seed<=32;seed++) {
        RNG r(seed);auto result=model_unique_sample(states,12,posterior,r,[](size_t){return true;},infinity);
        std::set<size_t> found;
        for(auto s:result){found.insert(s.index);require(s.mass==1.,"Nonunit mass");}
        require(found.size()==12&&result.size()==12,"Breadth lost");
        require(found.count(0),"Single modeled state missing despite spare slot");
    }
    RNG r(99);auto all=model_unique_sample(states,256,posterior,r,[](size_t i){return i%2==0;},infinity);
    require(all.size()==10,"Sparse eligibility not exhausted correctly");
    for(auto s:all)require(s.index%2==0,"Excluded state returned");
    auto none=model_unique_sample(states,5,posterior,r,[](size_t){return false;},infinity);
    require(none.empty(),"Empty eligibility failed");
    StateWeights empty;auto broad=model_unique_sample(states,11,empty,r,[](size_t){return true;},infinity);
    std::set<size_t> unique;for(auto s:broad)unique.insert(s.index);
    require(unique.size()==11,"Uniform refill lost breadth");
    bool expired=false;try{model_unique_sample(states,5,posterior,r,[](size_t){return true;},now()-1.);}catch(const Deadline&){expired=true;}
    require(expired,"Deadline ignored");
    // Private observation invariance of the unchanged opponent policy.
    State a=initial.states[0],b=a;b.erase(59);b.put(43,4,false);
    require(observation(a,true)==observation(b,true),"Hidden-change fixture invalid");
    auto ma=actions(a),mb=actions(b);require(ma.size()==mb.size(),"Private legal actions changed");
    auto pa=opponent_policy(a,ma),pb=opponent_policy(b,mb);
    for(size_t i=0;i<pa.size();i++)require(uci(ma[i])==uci(mb[i])&&std::abs(pa[i]-pb[i])<1e-12,"Hidden truth changed policy");
    std::cout<<"All opponent proposal invariants passed\n";
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
