#pragma once

// Include after support_recovery.hpp. All work remains isolated until the
// complete current private-operation prefix has been replayed and validated.
namespace obscuro {
#ifdef FOW_INCREMENTAL_RECOVERY_TESTS
inline std::function<void(const char*,size_t)> incremental_recovery_test_hook;
#endif
inline void incremental_recovery_check(double deadline,const char* stage,size_t count=0) {
#ifdef FOW_INCREMENTAL_RECOVERY_TESTS
    if(incremental_recovery_test_hook)incremental_recovery_test_hook(stage,count);
#else
    (void)stage;(void)count;
#endif
    check_time(deadline);
}

struct IncrementalRecovery : SupportRecovery {
    bool enabled=false;
    static constexpr size_t episode_call_limit=8;
    static constexpr size_t move_limit=4096;
    size_t resumes=0,calls=0,resumed_successes=0,completed_operations=0,generated_children=0;
    size_t episode_calls=0,capacity_blocks=0,expired_episodes=0,invariant_failures=0;

private:
    using Successors=std::unordered_set<State,Hash>;
    enum class Phase {Clone,Ready,Observe,OwnMove,Materialize,Cleanup,Validate,Retired};
    struct Key {
        const Pool* pool=nullptr;
        const State* data=nullptr;
        size_t cursor=0,size=0,capacity=0;
        bool operator==(const Key& b)const{
            return pool==b.pool&&data==b.data&&cursor==b.cursor&&size==b.size&&capacity==b.capacity;
        }
    };
    struct Task {
        Key key;
        std::unique_ptr<Pool> pool;
        Phase phase=Phase::Clone;
        size_t clone=0,cursor=0,input=0,child=0,materialized=0,validation=0,cleanup=0;
        size_t validation_target=0,generated=0;
        bool resumed=false,own=false,enemy=false,children_ready=false,legal=false;
        bool materialization_ready=false;
        std::string operation,validation_view;
        Move own_move{};
        std::unique_ptr<Evidence> evidence,validation_evidence;
        std::vector<Move> children;
        Successors next;
        Successors::const_iterator material_iterator{};
        std::vector<State> output;
    };
    std::unique_ptr<Task> task;
    bool episode_open=false,episode_finished=false,episode_expired=false;
    size_t original_cursor=0;
    bool original_side=false;
    size_t original_capacity=0;
    std::vector<Key> episode_keys,blocked;

    static Key key_of(const Checkpoint& checkpoint){
        return {checkpoint.pool.get(),checkpoint.pool->states.data(),checkpoint.cursor,
                checkpoint.pool->states.size(),checkpoint.pool->capacity};
    }
    Checkpoint* lookup(const Key& key){
        for(auto& checkpoint:checkpoints)if(key_of(checkpoint)==key)return &checkpoint;
        return nullptr;
    }
    bool is_blocked(const Key& key)const{
        return std::find(blocked.begin(),blocked.end(),key)!=blocked.end();
    }
    void block(const Key& key){if(!is_blocked(key))blocked.push_back(key);}
    bool has_new_checkpoint()const{
        for(const auto& checkpoint:checkpoints){
            Key key=key_of(checkpoint);
            if(!checkpoint.rejected&&std::find(episode_keys.begin(),episode_keys.end(),key)==episode_keys.end())return true;
        }
        return false;
    }
    void begin_episode(const Pool& live,const BeliefUpdates& updates){
        task.reset();episode_keys.clear();blocked.clear();
        for(size_t i=checkpoints.size();i>0;i--)episode_keys.push_back(key_of(checkpoints[i-1]));
        episode_open=true;episode_finished=false;episode_expired=false;episode_calls=0;
        original_cursor=updates.completed;original_side=live.side;original_capacity=live.capacity;
    }
    void close_valid_episode(){
        task.reset();episode_keys.clear();blocked.clear();
        episode_open=false;episode_finished=false;episode_expired=false;episode_calls=0;
    }
    void retire_task(){
        if(!task)return;
        task->phase=Phase::Retired;
        // Releasing contiguous buffers is bounded allocator work. Hash nodes
        // require one destruction each and must be drained within later slices.
        if(task->next.empty())task.reset();
    }
    void cleanup_retired(double deadline){
        if(!task||task->phase!=Phase::Retired)return;
        while(!task->next.empty()){
            incremental_recovery_check(deadline,"retired-cleanup",task->cleanup);
            task->next.erase(task->next.begin());task->cleanup++;
        }
        task.reset();
    }
    void expire_episode(){
        for(const auto& key:episode_keys)block(key);
        retire_task();episode_finished=true;episode_expired=true;expired_episodes++;
        last_error="incremental recovery episode exceeded eight calls";
    }
    void progress(){
        if(task){last_cursor=task->cursor;last_statecount=task->pool?task->pool->states.size():0;}
    }
    bool start_task(const Pool& live,double deadline){
        for(const auto& key:episode_keys){
            auto* checkpoint=lookup(key);
            if(!checkpoint||checkpoint->rejected||is_blocked(key))continue;
            if(key.cursor>original_cursor||key.cursor>journal.size()||key.pool->side!=live.side||key.capacity!=live.capacity){
                block(key);invariant_failures++;last_error="incremental checkpoint configuration changed";continue;
            }
            if(key.size>state_limit||key.size>key.capacity){
                block(key);capacity_blocks++;last_error="Native belief: capacity";continue;
            }
            incremental_recovery_check(deadline,"task-start",key.cursor);
            auto next=std::make_unique<Task>();next->key=key;next->cursor=key.cursor;
            next->pool=std::make_unique<Pool>(key.pool->side,key.pool->capacity);
            next->pool->states.clear();next->pool->started=key.pool->started;next->pool->pending=key.pool->pending;
            next->pool->error=key.pool->error;next->pool->generated=key.pool->generated;
            // Installing before reserve preserves task identity if its allocation
            // consumes the remaining slice; clone progress then resumes at zero.
            task=std::move(next);attempts++;last_attempts++;
            task->pool->states.reserve(key.size);
            incremental_recovery_check(deadline,"clone-reserved",key.size);
            return true;
        }
        episode_finished=true;
        if(last_error.empty())last_error="no unblocked incremental checkpoint";
        return false;
    }
    void prepare_operation(Task& t,double deadline){
        incremental_recovery_check(deadline,"operation-start",t.cursor);
        auto operation=journal[t.cursor];t.own=operation.first;t.operation=operation.second;
        t.input=t.child=t.materialized=t.cleanup=t.generated=0;
        t.children.clear();t.children_ready=false;t.legal=false;t.materialization_ready=false;
        t.output.clear();t.evidence.reset();t.validation_evidence.reset();t.validation=0;
        if(!t.next.empty())throw std::runtime_error("incremental successor cleanup incomplete");
        if(t.own)t.own_move=parse_move(t.operation);
        else{t.evidence=std::make_unique<Evidence>(t.operation,t.pool->side);t.enemy=t.pool->started&&!t.pool->pending;}
        t.next.reserve(std::min({t.pool->capacity,state_limit,t.pool->states.size()}));
        t.phase=t.own?Phase::OwnMove:Phase::Observe;
        incremental_recovery_check(deadline,"operation-prepared",t.cursor);
    }
    void prepare_children(Task& t,double deadline){
        if(t.children_ready)return;
        incremental_recovery_check(deadline,"moves-before",t.input);
        t.children.clear();t.child=0;t.legal=false;
        const auto& state=t.pool->states[t.input];
        // One rules-board expansion is bounded by the finite 64-square board.
        // Keep its completed move list even if the post-expansion check expires.
        moves(state,state.turn,[&](Move move){
            if(t.children.size()>=move_limit)throw std::runtime_error("incremental move-list limit");
            t.children.push_back(move);
        });
        t.children_ready=true;
        incremental_recovery_check(deadline,"moves-ready",t.children.size());
    }
    void insert(Task& t,const State& state){
        size_t limit=std::min(t.pool->capacity,state_limit);
        if(t.next.size()>=limit&&t.next.find(state)==t.next.end())throw SupportRecoveryCapacity();
        t.next.insert(state);
    }
    void advance_input(Task& t){
        t.input++;t.child=0;t.children.clear();t.children_ready=false;t.legal=false;
    }
    void enumerate_observation(Task& t,double deadline){
        while(t.input<t.pool->states.size()){
            incremental_recovery_check(deadline,"observe-input",t.input);
            const auto& state=t.pool->states[t.input];
            if(t.enemy)prepare_children(t,deadline);
            size_t count=t.enemy?t.children.size():1;
            while(t.child<count){
                incremental_recovery_check(deadline,"observe-child",t.generated);
                State child=t.enemy?::apply(state,t.children[t.child]):state;
                bool check=t.enemy||t.pool->pending;
                bool mover=t.enemy?!t.pool->side:t.pool->side;
                if(child.halfmove<100&&(!check||survived(child,mover))&&t.evidence->matches(child))insert(t,child);
                // The cursor advances only after this successor was processed.
                t.child++;t.generated++;generated_children++;
            }
            advance_input(t);
        }
        incremental_recovery_check(deadline,"enumeration-complete",t.generated);
        if(t.next.empty())throw SupportRecoveryEmpty();
        t.phase=Phase::Materialize;
    }
    void enumerate_move(Task& t,double deadline){
        while(t.input<t.pool->states.size()){
            incremental_recovery_check(deadline,"own-input",t.input);
            prepare_children(t,deadline);
            while(t.child<t.children.size()){
                incremental_recovery_check(deadline,"own-legal",t.child);
                const auto& move=t.children[t.child];
                t.legal|=move.from==t.own_move.from&&move.to==t.own_move.to&&move.promotion==t.own_move.promotion;
                t.child++;
            }
            if(!t.legal)throw std::runtime_error("Native belief: Inconsistent action set");
            incremental_recovery_check(deadline,"own-insert",t.input);
            insert(t,::apply(t.pool->states[t.input],t.own_move));
            advance_input(t);
        }
        incremental_recovery_check(deadline,"own-enumeration-complete",t.input);
        if(t.next.empty())throw std::runtime_error("incremental own move had empty input");
        t.phase=Phase::Materialize;
    }
    void materialize(Task& t,double deadline){
        if(!t.materialization_ready){
            incremental_recovery_check(deadline,"materialize-reserve-before",t.next.size());
            t.output.reserve(t.next.size());t.material_iterator=t.next.cbegin();t.materialization_ready=true;
            incremental_recovery_check(deadline,"materialize-reserve-after",t.next.size());
        }
        // next is immutable until the entire output vector has been built.
        while(t.material_iterator!=t.next.cend()){
            incremental_recovery_check(deadline,"materialize",t.materialized);
            t.output.push_back(*t.material_iterator);++t.material_iterator;t.materialized++;
        }
        incremental_recovery_check(deadline,"operation-commit",t.cursor);
        t.pool->states.swap(t.output);t.pool->error.clear();
        if(t.own)t.pool->pending=true;
        else{t.pool->started=true;t.pool->pending=false;t.pool->generated=t.generated;}
        t.cursor++;completed_operations++;t.phase=Phase::Cleanup;
    }
    void cleanup(Task& t,double deadline){
        while(!t.next.empty()){
            incremental_recovery_check(deadline,"cleanup",t.cleanup);
            t.next.erase(t.next.begin());t.cleanup++;
        }
        t.output.clear();t.children.clear();t.evidence.reset();t.phase=Phase::Ready;
    }

public:
    bool has_active()const{return task&&task->phase!=Phase::Retired;}
    size_t retired_nodes()const{return task&&task->phase==Phase::Retired?task->next.size():0;}
    size_t active_cursor()const{return task?task->cursor:last_cursor;}
    size_t input_cursor()const{return task?task->input:0;}
    size_t child_cursor()const{return task?task->child:0;}
    size_t materialize_cursor()const{return task?task->materialized:0;}
    size_t clone_cursor()const{return task?task->clone:0;}
    size_t validation_cursor()const{return task?task->validation:0;}
    std::string phase_name()const{
        if(!enabled)return "restart";
        if(!task)return episode_expired?"expired":episode_finished?"exhausted":"idle";
        switch(task->phase){
            case Phase::Clone:return "clone";case Phase::Ready:return "ready";
            case Phase::Observe:return "observe";case Phase::OwnMove:return "own-move";
            case Phase::Materialize:return "materialize";case Phase::Cleanup:return "cleanup";
            case Phase::Validate:return "validate";
            case Phase::Retired:return "retired-cleanup";
        }
        return "invalid";
    }

    bool recover(Pool& live,BeliefUpdates& updates,double deadline,const std::string& current_view){
        if(!enabled)return SupportRecovery::recover(live,updates,deadline,current_view);
        double start=now();calls++;last_attempts=0;last_error.clear();last_seconds=0.;
        const size_t target=journal.size();last_target=target;
        auto finish=[&](bool ok){progress();last_seconds=now()-start;return ok;};
        // Expiration/capacity can leave only bounded deallocation work. These
        // cleanup-only calls never consume another replay attempt or resume it.
        if(task&&task->phase==Phase::Retired){
            try{cleanup_retired(deadline);}
            catch(const Deadline& error){last_error=error.what();return finish(false);}
        }
        if(!updates.invalid){
            retire_task();
            try{cleanup_retired(deadline);}
            catch(const Deadline& error){last_error=error.what();return finish(false);}
            close_valid_episode();last_error="belief is not invalid";return finish(false);
        }
        if(!episode_open||(episode_finished&&has_new_checkpoint()))begin_episode(live,updates);
        if(episode_finished){last_error=episode_expired?"incremental recovery episode exhausted":"no unblocked incremental checkpoint";return finish(false);}
        if(updates.completed!=original_cursor||live.side!=original_side||live.capacity!=original_capacity){
            retire_task();episode_finished=true;invariant_failures++;
            last_error="live Pool or FIFO changed during incremental recovery";return finish(false);
        }
        if(target<original_cursor||target==0||journal.back().first||journal.back().second!=current_view){
            invariant_failures++;
            last_error="incremental current observation does not match journal endpoint";
            // Invalid caller input still consumes the finite episode allowance.
            if(++episode_calls>=episode_call_limit)expire_episode();return finish(false);
        }
        episode_calls++;
        if(task){resumes++;task->resumed=true;}
        auto suspend=[&](){if(episode_calls>=episode_call_limit)expire_episode();return finish(false);};
        while(true){
            try{
                incremental_recovery_check(deadline,"call-progress",episode_calls);
                if(journal.size()!=target){
                    if(task&&task->phase==Phase::Validate){task->phase=Phase::Ready;task->validation=0;task->validation_evidence.reset();}
                    last_error="journal advanced during incremental recovery call";return suspend();
                }
                if(task&&task->phase==Phase::Retired){cleanup_retired(deadline);continue;}
                if(!task&&!start_task(live,deadline))return finish(false);
                auto* checkpoint=lookup(task->key);
                if(!checkpoint||checkpoint->rejected)throw std::runtime_error("active incremental checkpoint changed");
                Task& t=*task;
                if(t.cursor>target)throw std::runtime_error("incremental journal moved backwards");
                if(t.phase==Phase::Validate&&(t.validation_target!=target||t.validation_view!=current_view)){
                    t.phase=Phase::Ready;t.validation=0;t.validation_evidence.reset();
                }
                switch(t.phase){
                    case Phase::Clone:
                        while(t.clone<checkpoint->pool->states.size()){
                            incremental_recovery_check(deadline,"clone",t.clone);
                            t.pool->states.push_back(checkpoint->pool->states[t.clone]);t.clone++;
                        }
                        incremental_recovery_check(deadline,"clone-complete",t.clone);
                        t.phase=Phase::Ready;break;
                    case Phase::Ready:
                        if(t.cursor<target)prepare_operation(t,deadline);
                        else{
                            if(!t.pool->started||t.pool->pending||t.pool->states.empty())
                                throw std::runtime_error("incremental replay is not at current observation phase");
                            t.validation=0;t.validation_target=target;t.validation_view=current_view;
                            t.validation_evidence=std::make_unique<Evidence>(current_view,live.side);t.phase=Phase::Validate;
                        }
                        break;
                    case Phase::Observe:enumerate_observation(t,deadline);break;
                    case Phase::OwnMove:enumerate_move(t,deadline);break;
                    case Phase::Materialize:materialize(t,deadline);break;
                    case Phase::Cleanup:cleanup(t,deadline);break;
                    case Phase::Retired:throw std::runtime_error("retired task reached replay dispatch");
                    case Phase::Validate:
                        while(t.validation<t.pool->states.size()){
                            incremental_recovery_check(deadline,"validate",t.validation);
                            const auto& state=t.pool->states[t.validation];
                            if(state.turn!=live.side||!t.validation_evidence->matches(state))
                                throw std::runtime_error("incremental replay mismatches current private observation");
                            t.validation++;
                        }
                        incremental_recovery_check(deadline,"before-commit",target);
                        if(journal.size()!=target){t.phase=Phase::Ready;t.validation=0;t.validation_evidence.reset();
                            last_error="journal advanced during incremental recovery call";return suspend();}
                        if(updates.completed!=original_cursor||!updates.invalid)
                            throw std::runtime_error("stale incremental FIFO endpoint");
                        std::swap(live,*t.pool);updates.pending.clear();updates.completed=target;
                        updates.invalid=false;updates.front_reduced=false;
                        if(updates.deferrals>updates.resumptions)updates.resumptions++;
                        successes++;if(t.resumed)resumed_successes++;
                        last_cursor=target;last_statecount=live.states.size();last_error.clear();
                        close_valid_episode();return finish(true);
                }
                progress();
            }catch(const Deadline& error){last_error=error.what();return suspend();}
            catch(const SupportRecoveryEmpty& error){
                progress();if(task){auto* checkpoint=lookup(task->key);
                    if(checkpoint){checkpoint->rejected=true;checkpoint->rejected_at=task->cursor;}
                    block(task->key);retire_task();}
                last_error=error.what();
            }catch(const SupportRecoveryCapacity& error){
                progress();if(task){block(task->key);retire_task();}capacity_blocks++;last_error=error.what();
            }catch(const std::runtime_error& error){
                progress();if(task){block(task->key);retire_task();}invariant_failures++;last_error=error.what();
            }
            // A completed failed trial may advance to the earlier checkpoint,
            // but never restart itself. All attempts share this call's deadline.
        }
    }
};
}
