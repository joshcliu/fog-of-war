// Experimental coverage sampling. These are feasible-state strata, not a
// Bayesian posterior or an estimate of the opponent's policy.
#pragma once
#include "runtime.hpp"

namespace obscuro {
struct SampledState {size_t index;double mass=1.;};
inline Vec immediate_loss_fractions(const std::vector<State>& states,const std::vector<size_t>& indices,
                                   const std::vector<Move>& actions,bool side,double deadline=infinity) {
    if(indices.empty())throw std::runtime_error("Empty safety sample");
    Vec losses(actions.size());
    for(size_t n=0;n<indices.size();n++){
        if((n&31)==0)check_time(deadline);
        for(size_t a=0;a<actions.size();a++){
            State child=::apply(states[indices[n]],actions[a]);
            U king=child.pieces[5]&child.colors[side];
            losses[a]+=!king||attacked(child,__builtin_ctzll(king),!side);
        }
    }
    for(auto& loss:losses)loss/=indices.size();
    return losses;
}
inline size_t guarded_choice(size_t selected,const Vec& losses,const Vec& values,double tolerance) {
    double cutoff=*std::min_element(losses.begin(),losses.end())+tolerance;
    if(losses[selected]<=cutoff)return selected;
    size_t best=selected;double value=-infinity;
    for(size_t a=0;a<losses.size();a++)if(losses[a]<=cutoff&&values[a]>value){best=a;value=values[a];}
    return best;
}
template<class Accept>
std::vector<SampledState> king_sample(const std::vector<State>& states,size_t count,
                                    bool side,RNG& rng,Accept accept,double deadline=infinity) {
    std::array<std::vector<size_t>,65> strata;
    size_t population=0,nonempty=0;
    for(size_t i=0;i<states.size();i++){
        if((i&1023)==0)check_time(deadline);
        if(!accept(i))continue;
        U king=states[i].pieces[5]&states[i].colors[!side];
        size_t key=king?size_t(__builtin_ctzll(king)):64;
        if(strata[key].empty())nonempty++;
        strata[key].push_back(i);population++;
    }
    count=std::min(count,population);
    if(!count)return {};
    // Cover every nonempty stratum when the sample budget permits. Otherwise
    // use ordinary uniform sampling: do not silently discard whole strata.
    if(count<nonempty){
        std::vector<SampledState> result;
        for(auto i:sample_indices(states.size(),count,rng,accept))result.push_back({i,1.});
        return result;
    }
    std::array<size_t,65> quota{};
    size_t assigned=0;
    for(size_t h=0;h<strata.size();h++)if(!strata[h].empty()){quota[h]=1;assigned++;}
    // Approximately proportional allocation after the coverage floor. Choosing
    // the most underrepresented stratum never exceeds its population.
    while(assigned<count){
        if((assigned&1023)==0)check_time(deadline);
        size_t best=0;double score=-1;
        for(size_t h=0;h<strata.size();h++)if(quota[h]<strata[h].size()){
            double ratio=double(strata[h].size())/(quota[h]+1.);
            if(ratio>score){best=h;score=ratio;}
        }
        quota[best]++;assigned++;
    }
    std::vector<SampledState> result;result.reserve(count);
    for(size_t h=0;h<strata.size();h++)if(quota[h]){
        // Inverse inclusion probability, scaled to mean 1 over this sample.
        // Thus sum(mass)==count and a stratum's total is count*N_h/N.
        double mass=double(strata[h].size())*count/(quota[h]*double(population));
        for(auto j:sample_indices(strata[h].size(),quota[h],rng))
            result.push_back({strata[h][j],mass});
    }
    std::shuffle(result.begin(),result.end(),rng);
    return result;
}
}
