// Isolated experiment. No main-pool restoration; only complete private endpoints
// may supply root weights. Every operation shares one own-turn allowance.
#pragma once
#include "knowledge.hpp"

namespace obscuro {
struct ModelScratch : std::runtime_error { using std::runtime_error::runtime_error; };
struct BudgetModel {
    bool side,started=false,pending=false,valid=true,use_policy=true;
    size_t limit=4096,scratch_limit=262144;
    RNG rng; StateWeights weights;
    double cap=.25,allowance=0,spent=0,shared_end=0,max_overrun=0,seconds=0;
    double move_seconds=0,observe_seconds=0,reseed_seconds=0,normalize_seconds=0;
    bool attempted=false,aborted=false,skipped=false,seeded=false;
    int aborts=0,empties=0,resets=0;
    std::string reason;
    BudgetModel(bool side_,uint64_t seed,bool enabled=true):side(side_),rng(seed) {
        if(!enabled){valid=false;return;}
        Pool initial(side,1);weights.emplace(initial.states[0],1.);
    }
    static double turn_budget(double remaining,double increment) {
        double reserve=std::min(.35,std::max(.015,.15*remaining));
        return std::min(std::max(0.,remaining-reserve),increment+remaining/35.);
    }
    void invalidate(){valid=false;weights.clear();}
    void begin(double budget,double deadline) {
        shared_end=deadline;allowance=std::max(0.,std::min({cap,.10*budget,deadline-now()}));
        spent=max_overrun=move_seconds=observe_seconds=reseed_seconds=normalize_seconds=0;
        attempted=aborted=skipped=seeded=false;reason.clear();
    }
    template<class Work> bool work(Work operation,double& phase) {
        double available=std::min(allowance-spent,shared_end-now());
        if(available<=0){skipped=true;if(reason.empty())reason="no-allowance";invalidate();return false;}
        attempted=true;double start=now(),deadline=std::min(shared_end,start+available);
        bool ok=true;
        try{operation(deadline);check_time(deadline);}
        catch(const Deadline&){reason="deadline";ok=false;}
        catch(const ModelScratch&){reason="scratch";ok=false;}
        if(!ok){invalidate();if(!aborted)aborts++;aborted=true;}
        double elapsed=now()-start;phase+=elapsed;spent+=elapsed;seconds+=elapsed;
        max_overrun=std::max(max_overrun,std::max(0.,now()-deadline));
        return ok;
    }
    void add(StateWeights& dest,const State& state,double weight) {
        auto found=dest.find(state);
        if(found!=dest.end()){found->second+=weight;return;}
        if(dest.size()>=scratch_limit)throw ModelScratch("Auxiliary scratch limit");
        dest.emplace(state,weight);
    }
    void compress(StateWeights& next,double deadline) {
        double start=now(),total=0;size_t n=0;
        for(auto& [s,w]:next){if((n++&63)==0)check_time(deadline);total+=w;}
        if(!(total>0)||!std::isfinite(total))throw std::runtime_error("Invalid model mass");
        for(auto& [s,w]:next){if((n++&63)==0)check_time(deadline);w/=total;}
        if(next.size()>limit){
            StateWeights sampled;double target=std::generate_canonical<double,53>(rng)/limit,cumulative=0.;size_t selected=0;
            for(auto& [s,w]:next){
                if((n++&63)==0)check_time(deadline);cumulative+=w;
                while(selected<limit&&target<cumulative){
                    if((selected&63)==0)check_time(deadline);
                    sampled[s]+=1./limit;target+=1./limit;selected++;
                }
            }
            if(selected<limit)sampled[next.begin()->first]+=double(limit-selected)/limit;
            next.swap(sampled);
        }
        check_time(deadline);normalize_seconds+=now()-start;
    }
    void move(Move action,double deadline) {
        StateWeights next;size_t n=0;
        for(auto& [s,w]:weights){if((n++&63)==0)check_time(deadline);add(next,::apply(s,action),w);}
        check_time(deadline);weights.swap(next);pending=true;
    }
    void observe(const std::string& text,double deadline) {
        Evidence evidence(text,side);bool enemy=started&&!pending;StateWeights next;size_t n=0;
        for(auto& [s,w]:weights){
            check_time(deadline);
            if(enemy){
                auto list=actions(s);if(list.empty())continue;
                auto p=use_policy?opponent_policy(s,list):Vec(list.size(),1./list.size());
                check_time(deadline);
                for(size_t a=0;a<list.size();a++){
                    if((n++&63)==0)check_time(deadline);State child=::apply(s,list[a]);
                    if(child.halfmove<100&&survived(child,!side)&&evidence.matches(child))add(next,child,w*p[a]);
                }
            }else if(s.halfmove<100&&(!pending||survived(s,side))&&evidence.matches(s))add(next,s,w);
        }
        if(next.empty()){invalidate();empties++;reason="empty";return;}
        compress(next,deadline);check_time(deadline);
        weights.swap(next);started=true;pending=false;
    }
    void update(const std::optional<Move>& own,const std::vector<std::string>& views) {
        if(!valid){skipped=true;reason="invalid";return;}
        if(own&&!work([&](double d){move(*own,d);},move_seconds))return;
        for(auto& view:views){
            if(!valid)break;
            if(!work([&](double d){observe(view,d);},observe_seconds))break;
        }
    }
    void reseed(const Pool& pool) {
        if(valid||pool.states.empty())return;
        work([&](double d){
            StateWeights next;size_t count=std::min(limit,pool.states.size());
            // Same uniform without-replacement law as sample_indices, with
            // checks inside the draw loop and bounded auxiliary storage.
            std::unordered_set<size_t> used;
            if(count==pool.states.size())for(size_t i=0;i<count;i++){
                if((i&63)==0)check_time(d);add(next,pool.states[i],1./count);
            }else while(used.size()<count){
                check_time(d);size_t i=std::uniform_int_distribution<size_t>(0,pool.states.size()-1)(rng);
                if(used.insert(i).second)add(next,pool.states[i],1./count);
            }
            check_time(d);weights.swap(next);started=pool.started;pending=pool.pending;
            valid=true;resets++;seeded=true;
        },reseed_seconds);
    }
    Metrics metrics() const {
        Metrics m;m.flag("modelValid",valid);m.flag("modelAttempted",attempted);m.flag("modelAborted",aborted);
        m.flag("modelSkipped",skipped);m.flag("modelSeeded",seeded);m.text("modelReason",reason);
        m.set("modelWorkSeconds",spent);m.set("modelAllowanceSeconds",allowance);m.set("modelDeadlineOverrunSeconds",max_overrun);
        m.set("modelMoveSeconds",move_seconds);m.set("modelObserveSeconds",observe_seconds);m.set("modelReseedSeconds",reseed_seconds);
        m.set("modelNormalizeSeconds",normalize_seconds);m.set("modelStates",weights.size());m.set("modelParticles",limit);
        m.set("modelResets",resets);m.set("modelAborts",aborts);m.set("modelEmpties",empties);m.set("modelSecondsTotal",seconds);
        m.set("modelRecoveries",0);return m;
    }
};
}
