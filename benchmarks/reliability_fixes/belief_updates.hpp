#pragma once
#include "policy.hpp"

namespace obscuro {
// A failed operation never consumes its private-history input. Own moves and
// both observation frames stay in protocol order until the live Pool commits.
struct BeliefUpdates {
    std::deque<std::pair<bool,std::string>> pending;
    bool invalid=false,front_reduced=false;
    size_t completed=0,deferrals=0,resumptions=0;
    int retries=0,extended_retries=0;
    double max_retry_seconds=0.;
    void enqueue(bool move,const std::string& text) {
        if(invalid)return;
        // More than the complete declared1000-ply match history. Fail explicitly
        // rather than silently dropping an old observation under memory pressure.
        if(pending.size()>=4096)throw std::runtime_error("Belief operation queue limit");
        pending.emplace_back(move,text);
    }
    bool ready()const{return !invalid&&pending.empty();}
    template<class Observe,class Move,class Reduce>
    void drain(double initial_end,double turn_end,double hard_end,
               Observe observe,Move move,Reduce reduce,std::vector<std::string>& events) {
        retries=extended_retries=0;max_retry_seconds=0.;
        if(invalid)return;
        bool was_deferred=deferrals>resumptions;
        while(!pending.empty()){
            double budget=initial_end-now();
            if(budget<=.002)break;
            const auto& op=pending.front();
            try {
                if(op.first)move(op.second,initial_end);
                else {
                    try{observe(op.second,budget);}
                    catch(const std::runtime_error& first){
                        std::string reason=first.what();
                        if(!dynamic_cast<const Deadline*>(&first)&&reason!="Native belief: capacity")throw;
                        events.push_back(reason);
                        if(!front_reduced){reduce(hard_end);front_reduced=true;}
                        double turn_left=turn_end-now();
                        double retry=std::min(belief_retry_budget(true,hard_end-now(),turn_left),turn_left-.02);
                        if(retry<=.002)throw Deadline("No belief retry reserve");
                        retries++;extended_retries+=retry>.05;
                        double started=now();
                        try{observe(op.second,retry);}
                        catch(...){max_retry_seconds=std::max(max_retry_seconds,now()-started);throw;}
                        max_retry_seconds=std::max(max_retry_seconds,now()-started);
                    }
                }
            }catch(const Deadline&){events.push_back("belief-deferred:deadline");break;}
            catch(const std::runtime_error& failure){
                std::string reason=failure.what();
                if(reason=="Native belief: empty"){
                    invalid=true;events.push_back("depleted:empty");break;
                }
                if(reason=="Native belief: capacity"){
                    events.push_back("belief-deferred:capacity");break;
                }
                throw;
            }
            pending.pop_front();front_reduced=false;completed++;
        }
        if(!invalid&&!pending.empty()){
            if(!was_deferred)deferrals++;
            events.push_back("belief-not-current");
        }else if(ready()&&was_deferred){resumptions++;events.push_back("belief-resumed");}
    }
};

// The legacy move API has no timer. Deferred catch-up needs an independently
// interruptible, transactional own-move operation as well as timed observation.
#ifdef FOW_RELIABILITY_TESTS
inline size_t timed_move_test_abort_after=0;
#endif
inline void reliable_move_pool(Pool& pool,const std::string& text,double deadline) {
    check_time(deadline);
    Move m=parse_move(text);
    std::unordered_set<State,Hash> next;next.reserve(pool.states.size());
    size_t count=0;
    for(const auto& state:pool.states){
#ifdef FOW_RELIABILITY_TESTS
        if(timed_move_test_abort_after&&count>=timed_move_test_abort_after)throw Deadline("Injected own-move deadline");
#endif
        if((count++&63)==0)check_time(deadline);
        bool legal=false;moves(state,state.turn,[&](Move a){
            legal|=a.from==m.from&&a.to==m.to&&a.promotion==m.promotion;
        });
        if(!legal)throw std::runtime_error("Native belief: Inconsistent action set");
        next.insert(apply(state,m));
    }
    std::vector<State> committed;committed.reserve(next.size());count=0;
    for(const auto& state:next){if((count++&1023)==0)check_time(deadline);committed.push_back(state);}
    check_time(deadline);
    pool.states.swap(committed);pool.pending=true;pool.error.clear();
}
}
