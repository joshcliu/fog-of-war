// Experimental proposal only: preserve breadth while preferring modeled worlds.
// Unit masses deliberately do not claim unbiased posterior/importance weights.
#pragma once
#include "sampling.hpp"

namespace obscuro {
template<class Accept>
std::vector<SampledState> model_unique_sample(const std::vector<State>& states,
        size_t count,const StateWeights& posterior,RNG& rng,Accept accept,double deadline) {
    check_time(deadline);
    std::vector<size_t> eligible;
    std::vector<std::pair<size_t,double>> modeled;
    for(size_t i=0;i<states.size();i++) {
        if((i&1023)==0)check_time(deadline);
        if(!accept(i))continue;
        eligible.push_back(i);
        auto it=posterior.find(states[i]);
        if(it!=posterior.end()&&it->second>0&&std::isfinite(it->second))modeled.emplace_back(i,it->second);
    }
    count=std::min(count,eligible.size());
    std::vector<SampledState> result;
    result.reserve(count);
    if(!count)return result;
    if(count==eligible.size()) {
        for(auto i:eligible)result.push_back({i,1.});
        return result;
    }
    std::unordered_set<size_t> used;
    auto add=[&](size_t i){if(used.insert(i).second)result.push_back({i,1.});};
    // A fixed half of the distinct slots is drawn uniformly before consulting
    // the model. This is broad coverage, not a guarantee to retain every threat.
    size_t uniform_count=(count+1)/2;
    for(auto j:sample_indices(eligible.size(),uniform_count,rng))add(eligible[j]);
    // Exponential-race keys implement weighted sampling without replacement.
    // With sparse model support, unused slots revert to uniform distinct draws.
    std::vector<std::pair<double,size_t>> keys;
    for(auto [i,w]:modeled)if(!used.count(i)) {
        check_time(deadline);
        double u=std::max(std::generate_canonical<double,53>(rng),std::numeric_limits<double>::min());
        keys.emplace_back(-std::log(u)/w,i);
    }
    size_t take=std::min(count-result.size(),keys.size());
    std::partial_sort(keys.begin(),keys.begin()+take,keys.end());
    for(size_t j=0;j<take;j++)add(keys[j].second);
    if(result.size()<count) {
        auto remaining=sample_indices(eligible.size(),count-result.size(),rng,
            [&](size_t j){return !used.count(eligible[j]);});
        for(auto j:remaining)add(eligible[j]);
    }
    check_time(deadline);
    return result;
}
}
