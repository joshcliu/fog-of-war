#define FOW_RELIABILITY_TESTS
#define FOW_SUPPORT_RECOVERY_TESTS
#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>

using namespace obscuro;
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
bool same_pool(const Pool& a,const Pool& b){
    return a.side==b.side&&a.started==b.started&&a.pending==b.pending&&a.capacity==b.capacity&&
        a.states==b.states&&a.error==b.error&&a.generated==b.generated;
}
bool same_support(const Pool& a,const Pool& b){
    return a.side==b.side&&a.started==b.started&&a.pending==b.pending&&
        std::unordered_set<State,Hash>(a.states.begin(),a.states.end())==
        std::unordered_set<State,Hash>(b.states.begin(),b.states.end());
}
void record(SupportRecovery& recovery,BeliefUpdates& queue,bool own,const std::string& text){
    recovery.record(own,text);queue.enqueue(own,text);
}

struct RareFixture {
    State rare=from_fen("7k/8/8/8/n7/8/1P6/7K w - - 0 10");
    State common=from_fen("7k/8/8/n7/8/8/1P6/7K w - - 0 10");
    State after_own=::apply(rare,parse_move("b2b3"));
    State after_enemy=::apply(after_own,parse_move("h8g8"));
    std::string first=observation(rare,true);
    std::string own_view=observation(after_own,true);
    std::string current=observation(after_enemy,true);
    Pool full{true,1000};
    RareFixture(){
        full.states={common,rare};
        require(observation(common,true)==first,"Fixture predecessor was already distinguishable");
        require(observation(::apply(common,parse_move("b2b3")),true)!=own_view,"Fixture did not reveal rare predecessor");
    }
    Pool expected()const{
        Pool result=full;observe_pool(result,first);reliable_move_pool(result,"b2b3",now()+2);
        observe_pool(result,own_view);observe_pool(result,current);return result;
    }
};

void test_rare_support_and_cursors(){
    RareFixture fixture;Pool expected=fixture.expected();
    // All four checkpoint phases: initial, after initial observation, after
    // own move (pending=true), and between the two observation frames.
    for(size_t cursor=0;cursor<=3;cursor++){
        Pool full=fixture.full;SupportRecovery recovery;BeliefUpdates queue;
        std::vector<std::pair<bool,std::string>> ops{{false,fixture.first},{true,"b2b3"},
            {false,fixture.own_view},{false,fixture.current}};
        for(const auto& op:ops)recovery.record(op.first,op.second);
        for(size_t i=0;i<cursor;i++){
            if(ops[i].first)reliable_move_pool(full,ops[i].second,now()+2);
            else observe_pool(full,ops[i].second);
        }
        require(recovery.save(full,cursor,now()+2),"Could not save phase checkpoint");
        require(recovery.checkpoints[0].pool->started==full.started&&
                recovery.checkpoints[0].pool->pending==full.pending,"Checkpoint lost phase");
        Pool live=full;live.states={fixture.common};live.error="empty";live.generated=123;
        queue.completed=cursor;queue.invalid=true;queue.front_reduced=true;
        for(size_t i=cursor;i<ops.size();i++)queue.pending.push_back(ops[i]);
        require(recovery.recover(live,queue,now()+2,fixture.current),"Exact replay did not recover rare support");
        require(same_support(live,expected),"Checkpoint phase or cursor changed replay result");
        require(queue.ready()&&queue.completed==ops.size()&&!queue.front_reduced,"Recovery did not synchronize FIFO");
        require(recovery.successes==1&&recovery.attempts==1&&recovery.last_cursor==ops.size(),"Recovery metrics wrong");
    }

    // Demonstrate the mechanism: the reduced live predecessor really becomes
    // empty on the new observation, while the full checkpoint can recover it.
    Pool dropped=fixture.full;dropped.states={fixture.common};observe_pool(dropped,fixture.first);
    reliable_move_pool(dropped,"b2b3",now()+2);bool empty=false;
    try{SupportRecovery::observe_exact(dropped,fixture.own_view,now()+2);}
    catch(const SupportRecoveryEmpty&){empty=true;}
    require(empty,"Dropped-support fixture did not genuinely deplete");
}

void test_post_invalid_journal(){
    RareFixture fixture;SupportRecovery recovery;BeliefUpdates queue;Pool live=fixture.full;
    record(recovery,queue,false,fixture.first);observe_pool(live,fixture.first);
    queue.pending.clear();queue.completed=1;
    require(recovery.save(live,queue.completed,now()+2),"Could not save pre-reduction support");
    live.states={fixture.common};
    record(recovery,queue,true,"b2b3");record(recovery,queue,false,fixture.own_view);
    record(recovery,queue,false,fixture.current);
    reliable_move_pool(live,"b2b3",now()+2);queue.pending.pop_front();queue.completed++;
    queue.invalid=true;queue.front_reduced=true;
    // Even the unmodified FIFO drops these post-invalid enqueues. The separate
    // journal must still catch up through every subsequent private operation.
    State later_own=::apply(fixture.after_enemy,parse_move("h1g1"));
    State later_enemy=::apply(later_own,parse_move("g8h8"));
    record(recovery,queue,true,"h1g1");
    record(recovery,queue,false,observation(later_own,true));
    record(recovery,queue,false,observation(later_enemy,true));
    require(recovery.journal.size()==7&&queue.pending.size()==2,"Post-invalid fixture assumptions changed");
    require(recovery.recover(live,queue,now()+2,observation(later_enemy,true)),"Recovery stopped at stale failing turn");
    require(queue.ready()&&queue.completed==7,"Post-invalid FIFO cursor not current");
    for(const auto& state:live.states)require(Evidence(observation(later_enemy,true),true).matches(state)&&state.turn,
        "Recovered support is stale");
    require(std::find(live.states.begin(),live.states.end(),later_enemy)!=live.states.end(),"Known fixture path lost");
}

void test_capacity_empty_and_retry(){
    RareFixture fixture;Pool large=fixture.full;observe_pool(large,fixture.first);
    reliable_move_pool(large,"b2b3",now()+2);observe_pool(large,fixture.own_view);
    large.capacity=1;
    SupportRecovery capacity;capacity.record(false,fixture.current);
    require(capacity.save(large,0,now()+2),"Could not save capacity fixture");
    Pool live=large,before=live;BeliefUpdates queue;queue.invalid=true;
    require(!capacity.recover(live,queue,now()+2,fixture.current),"Capacity overflow unexpectedly succeeded");
    require(capacity.last_error=="Native belief: capacity"&&!capacity.checkpoints[0].rejected,
        "Capacity failure permanently rejected checkpoint");
    require(same_pool(live,before)&&queue.invalid&&queue.completed==0,"Capacity failure mutated live");
    size_t attempts=capacity.attempts;capacity.recover(live,queue,now()+2,fixture.current);
    require(capacity.attempts==attempts+1,"Capacity failure was not retryable");

    SupportRecovery empty;Pool bad=fixture.full;bad.states={fixture.common};
    empty.record(false,fixture.first);empty.record(true,"b2b3");empty.record(false,fixture.own_view);
    empty.record(false,fixture.current);require(empty.save(bad,0,now()+2),"Could not save empty fixture");
    live=bad;before=live;queue=BeliefUpdates{};queue.invalid=true;
    bool at_empty_operation=false;
    support_recovery_test_hook=[&](const char* point,size_t count){
        if(std::string(point)=="replay-operation")at_empty_operation=count==2;
        if(at_empty_operation&&std::string(point)=="observe-enumerated")throw Deadline("empty result missed deadline");
    };
    bool recovered=empty.recover(live,queue,now()+2,fixture.current);support_recovery_test_hook={};
    require(!recovered&&!empty.checkpoints[0].rejected&&same_pool(live,before),
        "Expired enumeration was classified as permanently empty");
    require(!empty.recover(live,queue,now()+2,fixture.current),"Inconsistent checkpoint unexpectedly recovered");
    require(empty.checkpoints[0].rejected&&empty.checkpoints[0].rejected_at==2,"Completed empty not recorded precisely");
    require(same_pool(live,before)&&queue.invalid,"Empty failure mutated live");
    attempts=empty.attempts;empty.record(false,fixture.current);empty.recover(live,queue,now()+2,fixture.current);
    require(empty.attempts==attempts,"Proven-empty checkpoint retried after suffix append");
}

void test_interruptions_and_stale_endpoint(){
    RareFixture fixture;
    for(const std::string stage:{"clone-copy","observe-input","observe-child","observe-materialize","observe-commit","before-commit"}){
        SupportRecovery recovery;BeliefUpdates queue;Pool live=fixture.full;
        recovery.record(false,fixture.first);recovery.record(true,"b2b3");
        recovery.record(false,fixture.own_view);recovery.record(false,fixture.current);
        require(recovery.save(live,0,now()+2),"Could not save interruption fixture");
        queue.invalid=true;queue.front_reduced=true;queue.pending.push_back({false,fixture.first});
        Pool before=live;auto pending=queue.pending;
        support_recovery_test_hook=[&](const char* point,size_t count){
            if(stage==point&&(stage!="clone-copy"||count>0))throw Deadline("injected replay deadline");
        };
        bool recovered=recovery.recover(live,queue,now()+2,fixture.current);support_recovery_test_hook={};
        require(!recovered&&same_pool(live,before),"Interrupted replay changed live Pool");
        require(queue.invalid&&queue.completed==0&&queue.front_reduced&&queue.pending==pending,
            "Interrupted replay consumed private operations");
        require(!recovery.checkpoints[0].rejected,"Deadline permanently rejected checkpoint");
        require(recovery.recover(live,queue,now()+2,fixture.current),"Interrupted trial could not retry");
    }

    SupportRecovery own;BeliefUpdates queue;Pool live=fixture.full;observe_pool(live,fixture.first);
    own.record(false,fixture.first);own.record(true,"b2b3");own.record(false,fixture.own_view);own.record(false,fixture.current);
    require(own.save(live,1,now()+2),"Could not save own-move interruption fixture");
    queue.completed=1;queue.invalid=true;Pool before=live;
    timed_move_test_abort_after=1;
    bool recovered=own.recover(live,queue,now()+2,fixture.current);timed_move_test_abort_after=0;
    require(!recovered&&same_pool(live,before)&&queue.completed==1&&queue.invalid,
        "Interrupted own move mutated live or consumed cursor");
    require(own.recover(live,queue,now()+2,fixture.current),"Own-move deadline became permanent");

    SupportRecovery stale;queue=BeliefUpdates{};live=fixture.full;queue.invalid=true;
    stale.record(false,fixture.first);stale.record(true,"b2b3");stale.record(false,fixture.own_view);stale.record(false,fixture.current);
    require(stale.save(live,0,now()+2),"Could not save stale fixture");before=live;
    support_recovery_test_hook=[&](const char* point,size_t){
        if(std::string(point)=="before-commit")stale.record(false,fixture.current);
    };
    recovered=stale.recover(live,queue,now()+2,fixture.current);support_recovery_test_hook={};
    require(!recovered&&stale.last_error=="stale recovery endpoint"&&same_pool(live,before)&&queue.invalid,
        "Stale endpoint committed");
}

void test_checkpoint_policy_and_noop(){
    RareFixture fixture;SupportRecovery recovery;Pool full=fixture.full;
    Pool metadata=full;metadata.started=true;metadata.pending=true;metadata.generated=42;metadata.error="saved metadata";
    metadata.states[0].promoted=bit(32);metadata.states[0].rights=bit(7);
    metadata.states[0].ep=20;metadata.states[0].halfmove=17;metadata.states[0].fullmove=29;
    auto metadata_copy=SupportRecovery::full_clone(metadata,now()+2);
    require(same_pool(metadata,*metadata_copy),"Full clone lost Pool phase or State metadata");
    require(recovery.save(full,0,now()+2),"Initial checkpoint failed");
    Pool reduced=full;reduced.states={fixture.common};
    require(recovery.save(reduced,0,now()+2)&&recovery.checkpoints[0].pool->states.size()==2,
        "Same-cursor subset replaced full checkpoint");
    recovery.record(false,fixture.first);observe_pool(full,fixture.first);
    require(recovery.save(full,1,now()+2),"Second checkpoint failed");
    recovery.record(true,"b2b3");reliable_move_pool(full,"b2b3",now()+2);
    require(recovery.save(full,2,now()+2),"Latest checkpoint failed");
    require(recovery.checkpoints.size()==2&&recovery.checkpoints[0].cursor==0&&recovery.checkpoints[1].cursor==2,
        "Earliest/latest checkpoint policy wrong");
    require(!recovery.save(full,3,now()+2),"Out-of-journal checkpoint accepted");
    recovery.record(false,fixture.own_view);
    require(!recovery.save(full,3,now()-1)&&recovery.checkpoints[1].cursor==2,
        "Expired save replaced useful checkpoint");
    recovery.record(false,fixture.current);BeliefUpdates queue;queue.completed=2;queue.invalid=true;
    Pool live=full;std::vector<size_t> clones;
    support_recovery_test_hook=[&](const char* point,size_t){
        if(std::string(point)=="clone-begin"){
            clones.push_back(recovery.last_cursor);
            if(clones.size()==1)throw Deadline("inject latest trial failure");
        }
    };
    bool recovered=recovery.recover(live,queue,now()+2,fixture.current);support_recovery_test_hook={};
    require(recovered&&clones==std::vector<size_t>{2,0}&&recovery.last_attempts==2,
        "Did not try latest then earliest exactly once");

    SupportRecovery disabled;Pool before=live;queue.invalid=true;
    require(!disabled.recover(live,queue,now()+2,fixture.current)&&same_pool(live,before)&&queue.invalid,
        "No-checkpoint helper mutated live");
    require(!recovery.recover(live,queue,now()-1,fixture.current)&&same_pool(live,before),
        "Expired recovery mutated live");
    queue.invalid=false;require(!recovery.recover(live,queue,now()+2,fixture.current),"Recovery ran without genuine depletion");
    for(size_t i=0;i<SupportRecovery::journal_limit;i++)disabled.record(false,fixture.first);
    bool capped=false;try{disabled.record(false,fixture.first);}catch(const std::runtime_error&){capped=true;}
    require(capped&&disabled.journal.size()==SupportRecovery::journal_limit,"Journal was silently truncated or unbounded");
}

int main(){
    initialize();
    test_rare_support_and_cursors();
    test_post_invalid_journal();
    test_capacity_empty_and_retry();
    test_interruptions_and_stale_endpoint();
    test_checkpoint_policy_and_noop();
    std::cout<<"Exact support replay: rare support, phases, post-invalid history, transactional failures, caps and endpoint checks passed\n";
}
