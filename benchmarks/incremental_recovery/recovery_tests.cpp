#define FOW_RELIABILITY_TESTS
#define FOW_SUPPORT_RECOVERY_TESTS
#define FOW_INCREMENTAL_RECOVERY_TESTS
#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>

using namespace obscuro;
void require(bool ok,const char* text){if(!ok)throw std::runtime_error(text);}
bool same_pool(const Pool& a,const Pool& b){
    return a.side==b.side&&a.started==b.started&&a.pending==b.pending&&a.capacity==b.capacity&&
        a.states==b.states&&a.error==b.error&&a.generated==b.generated;
}
bool same_support(const Pool& a,const Pool& b){
    return a.side==b.side&&a.started==b.started&&a.pending==b.pending&&
        std::unordered_set<State,Hash>(a.states.begin(),a.states.end())==
        std::unordered_set<State,Hash>(b.states.begin(),b.states.end());
}
struct Fixture {
    State rare=from_fen("7k/8/8/8/n7/8/1P6/7K w - - 0 10");
    State common=from_fen("7k/8/8/n7/8/8/1P6/7K w - - 0 10");
    State own=::apply(rare,parse_move("b2b3"));
    State enemy=::apply(own,parse_move("h8g8"));
    std::string first=observation(rare,true),own_view=observation(own,true),current=observation(enemy,true);
    Pool full{true,1000};
    Fixture(){full.states={common,rare};require(observation(common,true)==first,"Fixture prior leaked hidden predecessor");}
    void configure(SupportRecovery& recovery)const{
        recovery.record(false,first);recovery.record(true,"b2b3");
        recovery.record(false,own_view);recovery.record(false,current);
        require(recovery.save(full,0,now()+2),"Fixture checkpoint save failed");
    }
    Pool expected()const{
        Pool p=full;observe_pool(p,first);move_pool(p,"b2b3");observe_pool(p,own_view);observe_pool(p,current);return p;
    }
};

void test_sliced_exactness(){
    Fixture f;Pool expected=f.expected();
    IncrementalRecovery uninterrupted;uninterrupted.enabled=true;f.configure(uninterrupted);
    Pool whole=f.full;BeliefUpdates whole_queue;whole_queue.invalid=true;
    require(uninterrupted.recover(whole,whole_queue,now()+2,f.current),"Uninterrupted incremental replay failed");
    require(same_support(whole,expected),"Incremental rules differ from native observation semantics");
    for(const std::string point:{"clone","observe-child","own-legal","own-insert","materialize","cleanup","validate"}){
        IncrementalRecovery recovery;recovery.enabled=true;f.configure(recovery);
        Pool live=f.full,before=live;BeliefUpdates queue;queue.invalid=true;queue.front_reduced=true;
        queue.pending={{false,f.first},{true,"b2b3"},{false,f.own_view},{false,f.current}};
        auto pending=queue.pending;bool injected=false;
        incremental_recovery_test_hook=[&](const char* stage,size_t count){
            if(!injected&&point==stage&&count>=1){injected=true;throw Deadline("injected incremental slice");}
        };
        bool ok=recovery.recover(live,queue,now()+2,f.current);incremental_recovery_test_hook={};
        require(injected&&!ok&&recovery.has_active(),"Slice did not preserve active trial");
        require(same_pool(live,before)&&queue.invalid&&queue.completed==0&&queue.front_reduced&&queue.pending==pending,
            "Partial trial changed live Pool or FIFO");
        require(!recovery.checkpoints[0].rejected,"Partial work permanently rejected checkpoint");
        if(point=="clone")require(recovery.clone_cursor()==1,"Clone cursor did not advance");
        if(point=="materialize")require(recovery.materialize_cursor()==1,"Materialization cursor did not advance");
        if(point=="validate")require(recovery.validation_cursor()==1,"Validation cursor did not advance");
        require(recovery.recover(live,queue,now()+2,f.current),"Suspended replay failed to finish");
        require(same_support(live,whole)&&queue.ready()&&queue.completed==4,"Sliced result differs from uninterrupted result");
        require(recovery.attempts==1&&recovery.calls==2&&recovery.resumes==1&&recovery.resumed_successes==1,
            "Suspended task restarted or resume metrics wrong");
        require(recovery.completed_operations==uninterrupted.completed_operations&&
                recovery.generated_children==uninterrupted.generated_children,"Resumed work repeated committed operations or children");
        require(!recovery.has_active(),"Success retained trial memory");
    }
}

void test_child_cursor_and_multiple_slices(){
    Fixture f;IncrementalRecovery recovery;recovery.enabled=true;f.configure(recovery);
    Pool live=f.full;BeliefUpdates queue;queue.invalid=true;
    // Interrupt two different successors of the same opponent expansion. The
    // first child must not be inserted or counted again after either return.
    for(size_t slice=1;slice<=2;slice++){
        bool injected=false;
        incremental_recovery_test_hook=[&](const char* stage,size_t count){
            if(!injected&&recovery.active_cursor()==3&&std::string(stage)=="observe-child"&&count>=slice){
                injected=true;throw Deadline("opponent-child slice");
            }
        };
        bool ok=recovery.recover(live,queue,now()+2,f.current);incremental_recovery_test_hook={};
        require(injected&&!ok&&recovery.phase_name()=="observe","Opponent expansion was not suspended");
        require(recovery.child_cursor()==slice,"Opponent child cursor restarted or skipped");
    }
    require(recovery.recover(live,queue,now()+2,f.current),"Repeated child slices failed to finish");
    require(same_support(live,f.expected())&&recovery.attempts==1&&recovery.resumes==2,"Child slices changed exact result");
}

void test_growing_endpoint(){
    Fixture f;
    for(bool append_inside_call:{false,true}){
        IncrementalRecovery recovery;recovery.enabled=true;f.configure(recovery);
        Pool live=f.full,before=live;BeliefUpdates queue;queue.invalid=true;
        State later_own=::apply(f.enemy,parse_move("h1g1"));
        State later_enemy=::apply(later_own,parse_move("g8h8"));
        std::string own_view=observation(later_own,true),current=observation(later_enemy,true);
        auto append=[&](){recovery.record(true,"h1g1");recovery.record(false,own_view);recovery.record(false,current);};
        bool injected=false;
        incremental_recovery_test_hook=[&](const char* point,size_t count){
            if(!injected&&((append_inside_call&&std::string(point)=="before-commit")||
                           (!append_inside_call&&std::string(point)=="validate"&&count==1))){
                injected=true;if(append_inside_call)append();else throw Deadline("validation slice");
            }
        };
        bool ok=recovery.recover(live,queue,now()+2,f.current);incremental_recovery_test_hook={};
        require(injected&&!ok&&same_pool(live,before)&&queue.invalid,"Old endpoint was committed");
        if(!append_inside_call)append();
        require(recovery.recover(live,queue,now()+2,current),"Replay did not catch up to appended private history");
        Pool expected=f.expected();move_pool(expected,"h1g1");observe_pool(expected,own_view);observe_pool(expected,current);
        require(same_support(live,expected)&&queue.completed==7&&queue.ready(),"Moving endpoint replay result wrong");
        require(recovery.attempts==1&&recovery.resumed_successes==1,"Endpoint growth restarted task");
    }
}

void test_empty_and_earlier_checkpoint(){
    Fixture f;IncrementalRecovery recovery;recovery.enabled=true;
    recovery.record(false,f.first);require(recovery.save(f.full,0,now()+2),"Earliest save failed");
    Pool reduced=f.full;reduced.states={f.common};observe_pool(reduced,f.first);
    require(recovery.save(reduced,1,now()+2),"Latest save failed");
    recovery.record(true,"b2b3");recovery.record(false,f.own_view);recovery.record(false,f.current);
    Pool live=reduced,before=live;BeliefUpdates queue;queue.completed=1;queue.invalid=true;
    bool injected=false;
    incremental_recovery_test_hook=[&](const char* point,size_t){
        if(!injected&&recovery.active_cursor()==2&&std::string(point)=="enumeration-complete"){
            injected=true;throw Deadline("empty scan missed slice deadline");
        }
    };
    bool ok=recovery.recover(live,queue,now()+2,f.current);incremental_recovery_test_hook={};
    require(injected&&!ok&&same_pool(live,before)&&!recovery.checkpoints[1].rejected,
        "Partial/expired empty support permanently rejected or mutated live");
    require(recovery.recover(live,queue,now()+2,f.current),"Earlier full checkpoint failed after latest became empty");
    require(recovery.checkpoints[1].rejected&&recovery.checkpoints[1].rejected_at==2&&
            !recovery.checkpoints[0].rejected&&recovery.attempts==2,"Wrong checkpoint rejection or retry count");
    require(same_support(live,f.expected()),"Earlier checkpoint produced wrong support");
    require(recovery.resumed_successes==0,"Successful fresh earlier task was incorrectly counted as resumed");
}

void test_capacity_and_episode_limit(){
    Fixture f;Pool small=f.full;observe_pool(small,f.first);move_pool(small,"b2b3");observe_pool(small,f.own_view);
    small.capacity=1;IncrementalRecovery capacity;capacity.enabled=true;
    capacity.record(false,f.current);require(capacity.save(small,0,now()+2),"Capacity fixture save failed");
    Pool live=small,before=live;BeliefUpdates queue;queue.invalid=true;
    require(!capacity.recover(live,queue,now()+2,f.current)&&capacity.capacity_blocks==1,
        "Capacity overflow not blocked");
    require(!capacity.checkpoints[0].rejected&&!capacity.has_active()&&same_pool(live,before),
        "Capacity was treated as empty or mutated live");
    for(int i=0;i<10;i++)capacity.recover(live,queue,now()+2,f.current);
    require(capacity.attempts==1&&capacity.capacity_blocks==1,"Capacity-full prefix retried indefinitely");

    IncrementalRecovery capped;capped.enabled=true;f.configure(capped);live=f.full;before=live;queue=BeliefUpdates{};queue.invalid=true;
    incremental_recovery_test_hook=[](const char* point,size_t count){
        if(std::string(point)=="observe-child"&&count==1)throw Deadline("one retained successor");
    };
    for(size_t call=1;call<=IncrementalRecovery::episode_call_limit;call++){
        require(!capped.recover(live,queue,now()+2,f.current),"Forced timeout unexpectedly recovered");
        require(same_pool(live,before)&&queue.invalid&&queue.completed==0,"Expired trial mutated live");
        require(capped.episode_calls==call,"Episode call counter wrong");
    }
    incremental_recovery_test_hook={};
    require(!capped.has_active()&&capped.expired_episodes==1&&capped.retired_nodes()==1&&
            capped.phase_name()=="retired-cleanup","Eight-call cap did not retire populated trial");
    size_t attempts=capped.attempts;
    incremental_recovery_test_hook=[](const char* point,size_t){
        if(std::string(point)=="retired-cleanup")throw Deadline("no cleanup budget");
    };
    require(!capped.recover(live,queue,now()+2,f.current)&&capped.retired_nodes()==1&&capped.attempts==attempts,
        "Retired populated set was destroyed after cleanup deadline");
    incremental_recovery_test_hook={};
    require(!capped.recover(live,queue,now()+2,f.current)&&capped.attempts==attempts,
        "Expired checkpoint restarted on ninth call");
    require(capped.retired_nodes()==0&&capped.phase_name()=="expired","Budgeted retired cleanup failed to release memory");
    // Merely extending the failing history must not reset the episode allowance.
    capped.record(false,f.current);capped.recover(live,queue,now()+2,f.current);
    require(capped.attempts==attempts&&capped.expired_episodes==1,"Appended history restarted exhausted episode");
}

void test_checkpoint_identity_and_default_off(){
    Fixture f;IncrementalRecovery changed;changed.enabled=true;f.configure(changed);
    Pool live=f.full,before=live;BeliefUpdates queue;queue.invalid=true;bool injected=false;
    incremental_recovery_test_hook=[&](const char* point,size_t count){
        if(!injected&&std::string(point)=="clone"&&count==1){injected=true;throw Deadline("pause clone");}
    };
    require(!changed.recover(live,queue,now()+2,f.current),"Identity fixture failed to suspend");incremental_recovery_test_hook={};
    changed.checkpoints[0].pool=std::make_unique<Pool>(f.full);
    require(!changed.recover(live,queue,now()+2,f.current)&&same_pool(live,before)&&queue.invalid,
        "Replaced checkpoint allowed stale partial clone to commit");
    require(changed.invariant_failures>0,"Checkpoint identity change was not diagnosed");

    SupportRecovery base;IncrementalRecovery off;f.configure(base);f.configure(off);
    Pool a=f.full,b=f.full;BeliefUpdates qa,qb;qa.invalid=qb.invalid=true;
    require(!off.enabled,"Incremental recovery default enabled");
    require(base.recover(a,qa,now()+2,f.current)&&off.recover(b,qb,now()+2,f.current),"Disabled delegation failed");
    require(same_support(a,b)&&base.attempts==off.attempts&&base.successes==off.successes&&
            off.calls==0&&off.resumes==0&&!off.has_active(),"Disabled mode changed base recovery behavior");
    IncrementalRecovery blank;blank.enabled=true;live=f.full;before=live;queue=BeliefUpdates{};queue.invalid=true;
    blank.record(false,f.first);
    require(!blank.recover(live,queue,now()+2,f.first)&&same_pool(live,before),"No-checkpoint recovery mutated live");
}

int main(){
    initialize();
    test_sliced_exactness();test_child_cursor_and_multiple_slices();test_growing_endpoint();
    test_empty_and_earlier_checkpoint();test_capacity_and_episode_limit();test_checkpoint_identity_and_default_off();
    std::cout<<"Incremental recovery: exact slices, retained child cursors, endpoint growth, bounded episodes and default-off parity passed\n";
}
