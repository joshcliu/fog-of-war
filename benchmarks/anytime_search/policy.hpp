// A small, turn-local publication. It owns no search nodes and consumes no RNG.
#pragma once
#include "runtime.hpp"
namespace obscuro {
struct PolicyCheckpoint {
    Hist history=0;
    std::vector<Move> actions;
    Vec strategy;
    std::vector<bool> stable;
    double pmax=0.;
    size_t roots=0;
    uint64_t iterations=0,publications=0;
    std::string stage;
    void clear(Hist current){*this=PolicyCheckpoint{};history=current;}
    bool ready(Hist current) const {return history==current&&!actions.empty();}
    void publish(Hist current,const std::vector<Move>& moves,const Vec& probabilities,
                 const std::vector<bool>& support,double max_enter,size_t boards,
                 uint64_t count,const std::string& source){
        if(current!=history||moves.empty()||moves.size()!=probabilities.size()||
           support.size()!=moves.size()||!std::isfinite(max_enter)||max_enter<0.||max_enter>1.000001)
            throw std::runtime_error("Invalid anytime policy endpoint");
        double mass=0.;for(double p:probabilities){
            if(!std::isfinite(p)||p<0.)throw std::runtime_error("Invalid anytime policy mass");
            mass+=p;
        }
        if(std::abs(mass-1.)>1e-8)throw std::runtime_error("Unnormalized anytime policy");
        if(!actions.empty()){
            if(actions.size()!=moves.size())throw std::runtime_error("Anytime action set changed");
            for(size_t i=0;i<moves.size();i++)if(uci(actions[i])!=uci(moves[i]))
                throw std::runtime_error("Anytime action set changed");
        }
        // Construct the replacement completely before committing. No deadline
        // checks or callbacks occur between publication and its final swap.
        PolicyCheckpoint next;next.history=current;next.actions=moves;next.strategy=probabilities;
        next.stable=support;next.pmax=max_enter;next.roots=boards;next.iterations=count;
        next.publications=publications+1;next.stage=source;
        std::swap(*this,next);
    }
};
}
