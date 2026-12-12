#include "belief.cpp"
#include "runtime.hpp"
#include "sampling.hpp"
#include "reply.hpp"
using namespace obscuro;
int main(){
    initialize();
    Pool pool(false,4000000);
    State start=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    auto menu=actions(start);
    auto full=latest_reply::policy(observation(start,true),true,menu,latest_reply::logits,latest_reply::head_parameters);
    pool.states.clear();
    std::vector<SampledState> picked;
    for(size_t i=0;i<menu.size();i+=2){
        picked.push_back({pool.states.size(),1.});
        pool.states.push_back(::apply(start,menu[i]));
    }
    ReplyWeights late;late.parents={start};
    late.weight(pool,picked,now());
    if(!late.expired || late.applied)throw std::logic_error("partial publication");
    for(auto r:picked)if(r.mass!=1.)throw std::logic_error("default weights lost");
    ReplyWeights complete;complete.parents={start};
    complete.weight(pool,picked,infinity);
    if(!complete.applied || complete.expired)throw std::logic_error("missing weight update");
    double sum=0.;
    for(size_t i=0;i<menu.size();i+=2)sum+=full[i];
    for(size_t i=0;i<picked.size();++i)
        if(std::abs(picked[i].mass-full[2*i]*picked.size()/sum)>1.e-10)
            throw std::logic_error("conditional weights disagree");
}
