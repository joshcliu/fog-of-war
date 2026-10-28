#define FOW_RELIABILITY_TESTS
#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>
using namespace obscuro;
void require(bool ok,const char* text){if(!ok)throw std::runtime_error(text);}
int main(){
    initialize();
    BeliefUpdates queue;std::vector<std::string> calls,events;
    queue.enqueue(false,"old-view");queue.enqueue(false,"new-view");
    bool fail=true;int attempts=0;
    auto observe=[&](const std::string& view,double budget){
        require(budget>0,"Unlimited observation call");calls.push_back(view);attempts++;
        if(fail)throw Deadline("injected temporary enumeration deadline");
    };
    auto move=[&](const std::string& text,double){calls.push_back("move:"+text);};
    auto reduce=[](double){};
    queue.drain(now()+2,now()+5,now()+20,observe,move,reduce,events);
    require(!queue.invalid&&queue.pending.size()==2&&queue.completed==0,"Deadline consumed history");
    require(attempts==2&&queue.extended_retries==1,"Expected initial and extended retry");
    queue.enqueue(true,"e2e4");queue.enqueue(false,"after-own");queue.enqueue(false,"after-opponent");
    fail=false;calls.clear();
    queue.drain(now()+2,now()+5,now()+20,observe,move,reduce,events);
    require(queue.ready()&&queue.resumptions==1,"Queue did not resume");
    require(calls==std::vector<std::string>{"old-view","new-view","move:e2e4","after-own","after-opponent"},"Private protocol reordered");
    queue.enqueue(false,"first");queue.enqueue(false,"second");
    auto partial=[&](const std::string& view,double){if(view=="second")throw Deadline("injected");};
    queue.drain(now()+2,now()+5,now()+20,partial,move,reduce,events);
    require(queue.pending.size()==1&&queue.pending.front().second=="second","Committed operation repeated");
    auto empty=[](const std::string&,double){throw std::runtime_error("Native belief: empty");};
    queue.drain(now()+2,now()+5,now()+20,empty,move,reduce,events);
    require(queue.invalid&&!queue.ready(),"Genuine empty support treated as temporary");

    Options opt;opt.adaptive=true;opt.reliability_fixes=true;opt.worlds=4;
    opt.rounds=2;opt.parallel=false;opt.seconds=.02;
    Agent bot(true,opt,true);State board=bot.belief.states[0];
    bot.search->previous_value=42.;
    bot.observe(observation(board,true));Move first=bot.choose(.02);
    require(!bot.depleted&&!bot.belief_updates.ready(),"Emergency permanently depleted belief");
    require(bot.search->previous_value==42.&&!bot.search->reuse_valid,"Emergency destroyed retained search after deadline");
    bot.record_move(first);board=::apply(board,first);bot.observe(observation(board,true));
    auto replies=actions(board);board=::apply(board,replies.front());bot.observe(observation(board,true));
    bot.choose(180.);
    require(!bot.depleted&&bot.belief_updates.ready(),"Emergency failed to catch up next turn");
    require(std::find(bot.belief.states.begin(),bot.belief.states.end(),board)!=bot.belief.states.end(),"Catch-up lost exact fixture truth");
    for(const auto& state:bot.belief.states)require(observation(state,true)==observation(board,true),"Catch-up missed current observation");

    Pool p(true,1000);auto before=p.states;bool phase=p.pending;
    bool deadline=false;
    try{reliable_move_pool(p,"e2e4",now()-1);}catch(const Deadline&){deadline=true;}
    require(deadline&&p.states==before&&p.pending==phase,"Interrupted own move committed state");
    reliable_move_pool(p,"e2e4",now()+1);
    require(p.pending&&p.states.size()==1&&p.states[0]==::apply(before[0],parse_move("e2e4")),"Own move catch-up wrong");

    Pool caught(true,100000),exact(true,100000);State start=exact.states[0];
    State after_own=::apply(start,parse_move("e2e4"));
    State after_enemy=::apply(after_own,parse_move("e7e5"));
    auto v0=observation(start,true),v1=observation(after_own,true),v2=observation(after_enemy,true);
    observe_pool(exact,v0);move_pool(exact,"e2e4");observe_pool(exact,v1);observe_pool(exact,v2);
    BeliefUpdates transcript;transcript.enqueue(false,v0);transcript.enqueue(true,"e2e4");
    transcript.enqueue(false,v1);transcript.enqueue(false,v2);
    bool interrupt=true;int own_moves=0;
    auto update=[&](const std::string& view,double budget){
        if(interrupt&&view==v1)throw Deadline("injected post-move timeout");
        observe_pool(caught,view,budget);
    };
    auto own=[&](const std::string& text,double deadline){reliable_move_pool(caught,text,deadline);own_moves++;};
    transcript.drain(now()+2,now()+5,now()+20,update,own,reduce,events);
    require(own_moves==1&&caught.pending&&transcript.pending.size()==2,"Own move not committed independently");
    interrupt=false;transcript.drain(now()+2,now()+5,now()+20,update,own,reduce,events);
    require(transcript.ready()&&own_moves==1,"Committed own move repeated");
    require(caught.started==exact.started&&caught.pending==exact.pending,"Catch-up phase differs from uninterrupted tracker");
    require(std::unordered_set<State,Hash>(caught.states.begin(),caught.states.end())==
            std::unordered_set<State,Hash>(exact.states.begin(),exact.states.end()),"Catch-up states differ from uninterrupted tracker");

    Pool several(false,100000);observe_pool(several,observation(start,false));
    observe_pool(several,observation(after_own,false));require(several.states.size()>1,"Own-move fixture did not branch");
    auto prior=several.states;bool was_started=several.started,was_pending=several.pending;
    timed_move_test_abort_after=1;deadline=false;
    try{reliable_move_pool(several,"d7d5",now()+1);}catch(const Deadline&){deadline=true;}
    timed_move_test_abort_after=0;
    require(deadline&&several.states==prior&&several.started==was_started&&several.pending==was_pending,"Partially computed own move mutated Pool");

    // Synthetic support multiplicity exercises the controller's size-based
    // short-clock reduction rule without relying on machine-speed timeouts.
    Agent short_clock(true,opt,true);short_clock.belief.states.resize(9000,start);
    short_clock.observe(observation(start,true));short_clock.choose(.1);
    require(short_clock.reductions==1,"Legacy short-clock reduction was disabled");
    std::cout<<"FIFO deadlines, ordered catch-up, true-empty handling, emergency recovery and transactional moves passed\n";
}
