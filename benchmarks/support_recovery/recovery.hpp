#pragma once

// Include after belief_updates.hpp and the native Pool/rules definitions.
// This helper owns only private observations and the player's executed moves.
namespace obscuro {

#ifdef FOW_SUPPORT_RECOVERY_TESTS
inline std::function<void(const char*,size_t)> support_recovery_test_hook;
#endif

inline void support_recovery_check(double deadline,const char* stage,size_t count=0) {
#ifdef FOW_SUPPORT_RECOVERY_TESTS
    if(support_recovery_test_hook)support_recovery_test_hook(stage,count);
#else
    (void)stage;(void)count;
#endif
    check_time(deadline);
}
inline void support_recovery_tick(double deadline,const char* stage,size_t count) {
#ifdef FOW_SUPPORT_RECOVERY_TESTS
    if(support_recovery_test_hook)support_recovery_test_hook(stage,count);
#else
    (void)stage;
#endif
    if((count&63)==0)check_time(deadline);
}

// These types distinguish completed enumeration from an interrupted operation.
struct SupportRecoveryEmpty : std::runtime_error {
    SupportRecoveryEmpty():std::runtime_error("Native belief: empty"){}
};
struct SupportRecoveryCapacity : std::runtime_error {
    SupportRecoveryCapacity():std::runtime_error("Native belief: capacity"){}
};

struct SupportRecovery {
    static constexpr size_t journal_limit=4096;
    static constexpr size_t state_limit=1000000;
    struct Checkpoint {
        size_t cursor=0;
        std::unique_ptr<Pool> pool;
        bool rejected=false;
        size_t rejected_at=0;
    };
    // Cursor c means that operations [0,c) have committed in the saved Pool.
    std::vector<std::pair<bool,std::string>> journal;
    std::vector<Checkpoint> checkpoints; // earliest, latest; at most two
    size_t attempts=0,successes=0,last_attempts=0;
    size_t last_cursor=0,last_target=0,last_statecount=0;
    std::string last_error,last_save_error;
    double last_seconds=0.,last_save_seconds=0.;

    void record(bool move,const std::string& text) {
        // Continue recording after BeliefUpdates::invalid. Recovery cannot
        // safely reconstruct the current position from only the failing turn.
        if(journal.size()>=journal_limit)throw std::runtime_error("Support recovery journal limit");
        journal.emplace_back(move,text);
    }

    static std::unique_ptr<Pool> full_clone(const Pool& source,double deadline) {
        support_recovery_check(deadline,"clone-begin");
        if(source.states.size()>state_limit||source.states.size()>source.capacity)
            throw SupportRecoveryCapacity();
        auto copy=std::make_unique<Pool>(source.side,source.capacity);
        copy->started=source.started;copy->pending=source.pending;
        copy->error=source.error;copy->generated=source.generated;
        copy->states.clear();
        support_recovery_check(deadline,"clone-reserve-before");
        copy->states.reserve(source.states.size());
        support_recovery_check(deadline,"clone-reserve-after");
        for(size_t i=0;i<source.states.size();i++){
            support_recovery_tick(deadline,"clone-copy",i);
            copy->states.push_back(source.states[i]);
        }
        support_recovery_check(deadline,"clone-end",copy->states.size());
        return copy;
    }

    bool save(const Pool& source,size_t committed,double deadline) {
        double start=now();last_save_error.clear();
        if(committed>journal.size()){
            last_save_error="checkpoint cursor exceeds journal";
            last_save_seconds=now()-start;return false;
        }
        for(const auto& checkpoint:checkpoints)if(checkpoint.cursor==committed){
            // Never replace a full pre-reduction Pool with a later subset.
            last_save_seconds=now()-start;return true;
        }
        if(!checkpoints.empty()&&committed<checkpoints.back().cursor){
            last_save_error="checkpoint cursor moved backwards";
            last_save_seconds=now()-start;return false;
        }
        if(source.states.empty()){
            last_save_error="cannot checkpoint empty support";
            last_save_seconds=now()-start;return false;
        }
        try{
            Checkpoint next;next.cursor=committed;next.pool=full_clone(source,deadline);
            support_recovery_check(deadline,"save-commit");
            if(checkpoints.size()<2)checkpoints.push_back(std::move(next));
            else checkpoints.back()=std::move(next);
            last_save_seconds=now()-start;return true;
        }catch(const std::runtime_error& error){
            last_save_error=error.what();last_save_seconds=now()-start;return false;
        }
    }

    // Native observation semantics, with an absolute deadline covering all
    // loops and the final materialization. No prior or successor sampling.
    static void observe_exact(Pool& pool,const std::string& view,double deadline) {
        support_recovery_check(deadline,"observe-begin");
        Evidence evidence(view,pool.side);
        bool enemy=pool.started&&!pool.pending;
        const size_t capacity=std::min(pool.capacity,state_limit);
        std::unordered_set<State,Hash> next;
        support_recovery_check(deadline,"observe-reserve-before");
        next.reserve(std::min(capacity,pool.states.size()));
        support_recovery_check(deadline,"observe-reserve-after");
        uint64_t generated=0;
        auto add=[&](const State& child,bool check,bool mover){
            support_recovery_tick(deadline,"observe-child",size_t(generated++));
            if(child.halfmove>=100||(check&&!survived(child,mover))||!evidence.matches(child))return;
            next.insert(child);
            if(next.size()>capacity)throw SupportRecoveryCapacity();
        };
        for(size_t i=0;i<pool.states.size();i++){
            support_recovery_tick(deadline,"observe-input",i);
            const auto& state=pool.states[i];
            if(enemy)moves(state,state.turn,[&](Move move){add(::apply(state,move),true,!pool.side);});
            else add(state,pool.pending,pool.side);
        }
        // An expired scan must never permanently reject a checkpoint as empty.
        support_recovery_check(deadline,"observe-enumerated",size_t(generated));
        if(next.empty())throw SupportRecoveryEmpty();
        std::vector<State> committed;
        support_recovery_check(deadline,"observe-materialize-reserve-before");
        committed.reserve(next.size());
        support_recovery_check(deadline,"observe-materialize-reserve-after");
        size_t count=0;
        for(const auto& state:next){
            support_recovery_tick(deadline,"observe-materialize",count++);
            committed.push_back(state);
        }
        support_recovery_check(deadline,"observe-commit",count);
        pool.states.swap(committed);pool.started=true;pool.pending=false;
        pool.error.clear();pool.generated=generated;
    }

    bool recover(Pool& live,BeliefUpdates& updates,double deadline,const std::string& current_view) {
        double start=now();last_seconds=0.;last_attempts=0;last_error.clear();
        const size_t target=journal.size(),original_cursor=updates.completed;
        last_target=target;last_cursor=original_cursor;last_statecount=0;
        auto finish=[&](bool ok){last_seconds=now()-start;return ok;};
        if(!updates.invalid){last_error="belief is not invalid";return finish(false);}
        if(original_cursor>target){last_error="live cursor exceeds journal";return finish(false);}
        std::vector<size_t> eligible;
        // Latest gets half of the initial available time when both can run.
        for(size_t i=checkpoints.size();i>0;i--)if(!checkpoints[i-1].rejected)eligible.push_back(i-1);
        if(eligible.empty()){last_error="no usable checkpoint";return finish(false);}
        for(size_t attempt=0;attempt<eligible.size();attempt++){
            if(now()>=deadline){last_error="recovery deadline";break;}
            auto& checkpoint=checkpoints[eligible[attempt]];
            last_cursor=checkpoint.cursor;last_statecount=0;
            double trial_end=deadline;
            if(attempt==0&&eligible.size()==2){double begin=now();trial_end=begin+(deadline-begin)*.5;}
            attempts++;last_attempts++;
            try{
                if(checkpoint.cursor>original_cursor||checkpoint.cursor>target)
                    throw std::runtime_error("checkpoint is ahead of live cursor");
                if(checkpoint.pool->side!=live.side||checkpoint.pool->capacity!=live.capacity)
                    throw std::runtime_error("checkpoint Pool configuration changed");
                auto trial=full_clone(*checkpoint.pool,trial_end);
                last_statecount=trial->states.size();
                for(size_t cursor=checkpoint.cursor;cursor<target;cursor++){
                    last_cursor=cursor;
                    support_recovery_check(trial_end,"replay-operation",cursor);
                    // Copy input so test hooks/future integration cannot leave
                    // a dangling reference if the append-only journal grows.
                    auto operation=journal[cursor];
                    if(operation.first){
                        reliable_move_pool(*trial,operation.second,trial_end);
                        support_recovery_check(trial_end,"replay-move-complete",cursor);
                    }else observe_exact(*trial,operation.second,trial_end);
                    last_cursor=cursor+1;last_statecount=trial->states.size();
                }
                if(!trial->started||trial->pending||trial->states.empty())
                    throw std::runtime_error("replay did not reach current observation phase");
                Evidence current(current_view,live.side);
                for(size_t i=0;i<trial->states.size();i++){
                    support_recovery_tick(trial_end,"validate-current",i);
                    if(trial->states[i].turn!=live.side||!current.matches(trial->states[i]))
                        throw std::runtime_error("replay does not match current private observation");
                }
                support_recovery_check(trial_end,"before-commit",target);
                if(journal.size()!=target||updates.completed!=original_cursor||!updates.invalid)
                    throw std::runtime_error("stale recovery endpoint");
                // No partial operation or trial state reaches live before here.
                std::swap(live,*trial);
                updates.pending.clear();updates.completed=target;
                updates.invalid=false;updates.front_reduced=false;
                if(updates.deferrals>updates.resumptions)updates.resumptions++;
                successes++;last_error.clear();last_cursor=target;last_statecount=live.states.size();
                trial.reset(); // Include destruction of the former live Pool in elapsed time.
                return finish(true);
            }catch(const SupportRecoveryEmpty& error){
                // Exact full-support enumeration reached empty at this prefix.
                // More suffix observations cannot make this checkpoint viable.
                checkpoint.rejected=true;checkpoint.rejected_at=last_cursor;
                last_error=error.what();
            }catch(const Deadline& error){last_error=error.what();}
            catch(const std::runtime_error& error){last_error=error.what();}
        }
        return finish(false);
    }

    size_t checkpoint_states() const {
        size_t count=0;for(const auto& checkpoint:checkpoints)count+=checkpoint.pool->states.size();return count;
    }
};
}
