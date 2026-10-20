// Experimental inference and observation-consistent short continuations.
#pragma once
#include "sampling.hpp"

namespace obscuro {
inline Vec visible_policy(const State& hypothesis,const std::vector<Move>& list,int style=0) {
    bool side=hypothesis.turn;
    Evidence view(observation(hypothesis,side),side);
    State known=hypothesis;known.pieces=view.pieces;known.colors=view.colors;
    static const double worth[]={1.,3.2,3.3,5.,9.,100.};
    Vec scores;
    auto center=[](int q){return 7.-std::abs(3.5-q%8)-std::abs(3.5-q/8);};
    for(auto m:list){
        State child=::apply(known,m);int kind=known.kind(m.from),victim=known.kind(m.to);
        double score=(victim<0?0.:worth[victim])*(style==1?2.:1.);
        if(m.promotion>=0)score+=worth[m.promotion]-1.;
        score+=(kind==1||kind==2?.18:.04)*(center(m.to)-center(m.from));
        if(kind==0)score+=.08*(side?m.to/8-m.from/8:m.from/8-m.to/8);
        if(kind==5&&std::abs(m.to-m.from)==2)score+=.5;
        U king=child.pieces[5]&child.colors[side];
        if(!king||attacked(child,__builtin_ctzll(king),!side))score-=100.;
        if(attacked(child,m.to,!side))score-=worth[child.kind(m.to)]*(style==2?1.:.5);
        scores.push_back(score);
    }
    return scores;
}
inline Vec opponent_policy(const State& hypothesis,const std::vector<Move>& list) {
    auto scores=visible_policy(hypothesis,list);double best=*std::max_element(scores.begin(),scores.end());
    Vec probabilities;for(auto v:scores)probabilities.push_back(std::exp(std::max(-30.,(v-best)/.8)));
    probabilities=normalized(std::move(probabilities));
    for(auto& p:probabilities)p=.8*p+.2/list.size();
    return probabilities;
}

struct ModeledBelief {
    bool side,started=false,pending=false,valid=true,use_policy=true;
    size_t limit=256;RNG rng;StateWeights weights;
    int resets=0,aborts=0;double seconds=0.;
    ModeledBelief(bool side_,uint64_t seed):side(side_),rng(seed) {
        Pool initial(side,1);weights.emplace(initial.states[0],1.);
    }
    void compress(StateWeights& next) {
        double total=0;for(auto& [s,w]:next)total+=w;
        if(total<=0)throw std::runtime_error("Empty model belief");
        for(auto& [s,w]:next)w/=total;
        if(next.size()<=limit)return;
        // Systematic resampling, aggregated by board. Multiplicity is retained.
        StateWeights sampled;double target=std::generate_canonical<double,53>(rng)/limit,cumulative=0.;
        size_t selected=0;
        for(auto& [s,w]:next){
            cumulative+=w;
            while(selected<limit&&target<cumulative){sampled[s]+=1./limit;target+=1./limit;selected++;}
        }
        if(selected<limit)sampled[next.begin()->first]+=double(limit-selected)/limit;
        next.swap(sampled);
    }
    void move(Move action) {
        if(!valid)return;
        StateWeights next;for(auto& [s,w]:weights)next[::apply(s,action)]+=w;
        weights.swap(next);pending=true;
    }
    void observe(const std::string& text,double deadline=infinity) {
        if(!valid)return;
        double begin=now();
        try{
            Evidence evidence(text,side);bool enemy=started&&!pending;StateWeights next;
            for(auto& [s,w]:weights){
                check_time(deadline);
                if(enemy){
                    auto list=actions(s);if(list.empty())continue;
                    auto p=use_policy?opponent_policy(s,list):Vec(list.size(),1./list.size());
                    for(size_t a=0;a<list.size();a++){
                        State child=::apply(s,list[a]);
                        if(child.halfmove<100&&survived(child,!side)&&evidence.matches(child))next[child]+=w*p[a];
                    }
                }else if(s.halfmove<100&&(!pending||survived(s,side))&&evidence.matches(s))next[s]+=w;
            }
            if(next.empty()){valid=false;weights.clear();}
            else {compress(next);weights.swap(next);started=true;pending=false;}
        }catch(const Deadline&){valid=false;weights.clear();aborts++;}
        seconds+=now()-begin;
    }
    void seed_from(const Pool& pool) {
        weights.clear();auto sample=sample_indices(pool.states.size(),limit,rng);
        for(auto i:sample)weights[pool.states[i]]+=1./sample.size();
        started=pool.started;pending=pool.pending;valid=!weights.empty();resets++;
    }
};

inline double continuation_leaf(const State& board,bool side) {
    if(auto t=terminal(board))return *t*(side?1:-1);
    static const double worth[]={1.,3.2,3.3,5.,9.,0.};double material=0.;
    for(int p=0;p<5;p++)material+=worth[p]*(
        __builtin_popcountll(board.pieces[p]&board.colors[side])-
        __builtin_popcountll(board.pieces[p]&board.colors[!side]));
    return .85*std::tanh(material/8.);
}
// One action for each indistinguishable observation, chosen from mean values.
// Taking a best response separately on every full board would leak information.
inline double common_reply_value(const std::vector<State>& boards,bool side,double deadline) {
    auto list=actions(boards.at(0));if(list.empty())return -double(boards.size());
    Vec sums(list.size());
    for(auto& board:boards){
        check_time(deadline);
        for(size_t a=0;a<list.size();a++)sums[a]+=continuation_leaf(::apply(board,list[a]),side);
    }
    return *std::max_element(sums.begin(),sums.end());
}
inline double short_continuation(const std::vector<State>& worlds,Move action,bool side,int style,double deadline) {
    double result=0.;std::map<std::string,std::vector<State>> observations;
    for(auto& world:worlds){
        check_time(deadline);auto child=::apply(world,action);
        if(auto t=terminal(child)){result+=*t*(side?1:-1);continue;}
        auto list=actions(child);auto scores=visible_policy(child,list,style);
        size_t best=size_t(std::max_element(scores.begin(),scores.end())-scores.begin());
        auto reply=::apply(child,list[best]);
        if(auto t=terminal(reply)){result+=*t*(side?1:-1);continue;}
        // Include both our intervening observations: private perfect recall.
        auto key=observation(child,side)+observation(reply,side);
        observations[key].push_back(reply);
    }
    for(auto& [key,boards]:observations)result+=common_reply_value(boards,side,deadline);
    return result/worlds.size();
}
struct ContinuationResult {size_t chosen=0;Vec values;size_t worlds=0,candidates=0;};
struct ContinuationGate {bool accepted;double original_loss,proposed_loss;size_t samples;};
inline ContinuationGate gate_continuation(const std::vector<State>& states,Move original,Move proposed,
                                         bool side,RNG& rng,double tolerance,double deadline) {
    auto indices=sample_indices(states.size(),4096,rng);
    auto losses=immediate_loss_fractions(states,indices,{original,proposed},side,deadline);
    return {losses[1]<=losses[0]+tolerance,losses[0],losses[1],indices.size()};
}
inline ContinuationResult continuation_choice(const std::vector<State>& states,const std::vector<Move>& actions_,
       const Vec& search_values,size_t original,RNG& rng,double deadline) {
    std::vector<State> worlds;for(auto i:sample_indices(states.size(),16,rng))worlds.push_back(states[i]);
    std::vector<size_t> ranked(actions_.size());std::iota(ranked.begin(),ranked.end(),0);
    std::stable_sort(ranked.begin(),ranked.end(),[&](size_t a,size_t b){return search_values[a]>search_values[b];});
    ranked.resize(std::min(size_t(4),ranked.size()));
    if(std::find(ranked.begin(),ranked.end(),original)==ranked.end())ranked.back()=original;
    ContinuationResult result;result.chosen=original;result.values=search_values;
    result.worlds=worlds.size();result.candidates=ranked.size();
    for(auto a:ranked){
        double robust=infinity;
        // Choose the worst whole continuation policy, not a different policy
        // independently for each hidden board. This is a bounded heuristic,
        // not the full multi-valued-state solving algorithm or a safety proof.
        for(int style=0;style<3;style++)robust=std::min(robust,short_continuation(worlds,actions_[a],states[0].turn,style,deadline));
        result.values[a]=.5*search_values[a]+.5*robust;
    }
    for(auto a:ranked)if(result.values[a]>result.values[result.chosen]+.03)result.chosen=a;
    return result;
}
}
