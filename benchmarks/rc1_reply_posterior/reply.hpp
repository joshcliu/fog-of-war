// A latest-reply likelihood changes only the group priors of existing fresh roots.
#pragma once
namespace obscuro {
namespace latest_reply {
#include "frozen_policy.hpp"
#include "reply_parameters.hpp"
}
struct ReplyWeights {
    std::vector<State> parents;
    double seconds=0., variation=0.;
    bool attempted=false, applied=false, expired=false;

    void weight(const Pool& belief,std::vector<SampledState>& picked,double deadline) {
        if(parents.empty() || picked.size()<2 || belief.overflow_updates || belief.states.size()>32768)return;
        attempted=true;
        const double start=now(), end=std::min(deadline-.05,start+.100-seconds);
        std::unordered_map<State,size_t,Hash> target;
        for(size_t i=0;i<picked.size();++i){
            if(!target.emplace(belief.states.at(picked[i].index),i).second)
                throw std::logic_error("duplicate sampled board");
        }
        Vec weights(picked.size());
        std::vector<std::pair<size_t,size_t>> hits;
        for(const State& parent:parents){
            if(now()>=end){expired=true;break;}
            const auto menu=actions(parent);
            hits.clear();
            for(size_t i=0;i<menu.size();++i){
                const auto it=target.find(::apply(parent,menu[i]));
                if(it!=target.end())hits.emplace_back(i,it->second);
            }
            if(hits.empty())continue;
            const auto p=latest_reply::policy(observation(parent,parent.turn),parent.turn,menu,
                                              latest_reply::logits,latest_reply::head_parameters);
            for(const auto& [i,j]:hits)weights[j]+=p[i];
        }
        // Uniform defaults stay in place until the entire calculation succeeds.
        if(now()>=end)expired=true;
        if(!expired){
            const double mean=std::accumulate(weights.begin(),weights.end(),0.)/weights.size();
            for(double w:weights)if(!(w>0. && std::isfinite(w)))throw std::logic_error("missing reply weight");
            for(size_t i=0;i<weights.size();++i){
                picked[i].mass=weights[i]/mean;
                variation+=std::abs(picked[i].mass-1.)/(2*weights.size());
            }
            applied=variation>1.e-12;
        }
        seconds+=now()-start;
    }
};
}
