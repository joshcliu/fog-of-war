// Experimental coverage sampling. These are feasible-state strata, not a
// Bayesian posterior or an estimate of the opponent's policy.
#pragma once
#include "runtime.hpp"

namespace obscuro {
struct SampledState {size_t index;double mass=1.;};
// Which king-neighborhood squares are attacked? Unlike king-location strata,
// these distinguish hidden threats even when the enemy king has not moved.
inline unsigned threat_signature(const State& s,bool side) {
    U king=s.pieces[5]&s.colors[side];if(!king)return 512;
    int square=__builtin_ctzll(king),f=square%8,r=square/8;unsigned key=0,at=0;
    for(int dr=-1;dr<=1;dr++)for(int df=-1;df<=1;df++,at++){
        int x=f+df,y=r+dr;
        if(x>=0&&x<8&&y>=0&&y<8&&attacked(s,y*8+x,!side))key|=1u<<at;
    }return key;
}
inline std::vector<size_t> threat_sample(const std::vector<State>& states,size_t count,bool side,
                                        RNG& rng,double deadline=infinity) {
    count=std::min(count,states.size());
    if(count==states.size()){std::vector<size_t> all(count);std::iota(all.begin(),all.end(),0);return all;}
    // Bound signature computation. The coverage guarantee is over this uniform
    // candidate reservoir, not every threat in the full feasible set.
    auto reservoir=sample_indices(states.size(),std::max(size_t(16384),count*4),rng);
    std::array<std::vector<size_t>,513> strata;
    for(size_t n=0;n<reservoir.size();n++){
        if((n&127)==0)check_time(deadline);
        auto i=reservoir[n];strata[threat_signature(states[i],side)].push_back(i);
    }
    std::vector<size_t> result;std::vector<size_t> nonempty;
    for(size_t h=0;h<strata.size();h++)if(!strata[h].empty())nonempty.push_back(h);
    std::shuffle(nonempty.begin(),nonempty.end(),rng);
    std::unordered_set<size_t> used;
    for(auto h:nonempty){
        if(result.size()==count)break;
        auto i=strata[h][std::uniform_int_distribution<size_t>(0,strata[h].size()-1)(rng)];
        result.push_back(i);used.insert(i);
    }
    // Spend the rest on ordinary coverage; do not equalize all threat strata.
    for(auto i:reservoir)if(result.size()<count&&used.insert(i).second)result.push_back(i);
    return result;
}

using StateWeights=std::unordered_map<State,double,Hash>;
template<class Accept>
std::vector<SampledState> model_sample(const std::vector<State>& states,size_t count,
                                     const StateWeights& posterior,RNG& rng,Accept accept,double deadline) {
    std::vector<size_t> modeled;Vec probabilities;
    for(size_t i=0;i<states.size();i++){
        if((i&1023)==0)check_time(deadline);
        auto found=posterior.find(states[i]);
        if(found!=posterior.end()&&accept(i)){modeled.push_back(i);probabilities.push_back(found->second);}
    }
    if(modeled.empty()){
        std::vector<SampledState> result;
        for(auto i:sample_indices(states.size(),count,rng,accept))result.push_back({i,1.});
        return result;
    }
    // Equal mixture of posterior and broad coverage. Draw with replacement,
    // aggregate duplicate worlds, and use multiplicity as their prior mass.
    probabilities=normalized(std::move(probabilities));std::map<size_t,size_t> counts;
    for(size_t n=0;n<count;n++){
        check_time(deadline);size_t i;
        if(std::bernoulli_distribution(.5)(rng))i=modeled[draw(probabilities,rng)];
        else {
            do{
                check_time(deadline);
                i=std::uniform_int_distribution<size_t>(0,states.size()-1)(rng);
            }while(!accept(i));
        }
        counts[i]++;
    }
    std::vector<SampledState> result;
    for(auto [i,n]:counts)result.push_back({i,double(n)});
    return result;
}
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
