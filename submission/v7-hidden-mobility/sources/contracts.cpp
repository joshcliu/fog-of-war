#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
#include <iostream>
using namespace obscuro;
int main(){
    initialize();
    State truth=Pool(false,1000).states[0];
    Pool exact(false,1000),control(false,8),extra(false,8);
    control.overflow_sample=extra.overflow_sample=3;extra.spare_limit=3;
    for(auto* p:{&exact,&control,&extra})observe_pool(*p,observation(truth,false));
    truth=apply(truth,parse_move("e2e4"));auto view=observation(truth,false);
    for(auto* p:{&exact,&control,&extra})observe_pool(*p,view);
    assert(extra.overflow_updates==1 && extra.states==control.states && extra.spare_boards.size()==3);
    for(auto& s:extra.spare_boards){
        assert(std::find(exact.states.begin(),exact.states.end(),s)!=exact.states.end());
        assert(std::find(extra.states.begin(),extra.states.end(),s)==extra.states.end());
    }
    Options opt;opt.paper_v2=opt.deep_reserve=true;opt.overflow_sample=8;opt.capacity=1000;
    Agent bot(false,opt,true);
    // Force an observed evidence contradiction in an otherwise legal opening.
    auto own=parse_move("d7d5"),response=parse_move("e4d5");
    auto middle=apply(truth,own),end=apply(middle,response);
    auto first=observation(middle,false),last=observation(end,false);
    bool worked=false;
    for(auto& wrong:exact.states){
        Pool trial(false,1000);trial.states={wrong};trial.started=true;move_pool(trial,"d7d5");
        if(!fb_observe(&trial,first.c_str(),0.)&&!fb_observe(&trial,last.c_str(),0.))continue;
        bot.belief.states={wrong};bot.belief.started=true;
        bot.belief.spare_boards=exact.states;bot.spare->snapshot(bot.belief);
        bot.record_move(own);bot.observe(first);bot.observe(last);
        bot.update_reference_views(now(),180.);
        Pool oracle=exact;move_pool(oracle,"d7d5");observe_pool(oracle,first);observe_pool(oracle,last);
        assert(bot.spare->successes==1 && !bot.belief.states.empty());
        for(auto& s:bot.belief.states)assert(std::find(oracle.states.begin(),oracle.states.end(),s)!=oracle.states.end());
        worked=true;break;
    }
    assert(worked);
    bot.spare->record(false,std::string(64,'?'));
    assert(!bot.spare->restore(bot.belief,180.));
    std::cout<<"Active sample order, disjoint reserve, two private views, restored endpoints and contradiction passed\n";
}
