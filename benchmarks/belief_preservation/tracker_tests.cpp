#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
namespace {
void require(bool v,const char* message){if(!v)throw std::runtime_error(message);}
std::unordered_set<State,Hash> setof(const std::vector<State>& states){return {states.begin(),states.end()};}
void finish(ExactSupport& b){
    size_t slices=0;while(!b.complete()){
        b.advance(now()+5.,7);require(!b.capacity_blocked,"Unexpected exact capacity");
        require(++slices<2000000,"Exact test did not finish");
    }
}
void finish(DeferredSupport& b){
    size_t slices=0;while(!b.complete()){
        b.advance(now()+5.,7,true);require(!b.capacity_blocked,"Unexpected archive capacity");
        require(++slices<2000000,"Backlog test did not finish");
    }
}
void equality(){
    for(bool side:{false,true}){
        Pool oracle(side,1000000),published(side,1000000);
        ExactSupport exact(side,1000000);DeferredSupport backlog(side,1000000);
        State truth=oracle.states.front();
        for(auto move:{"e2e4","d7d5","e4d5","d8d5","b1c3","d5a5"}){
            auto view=observation(truth,side);
            observe_pool(oracle,view);exact.append(false,view);backlog.append(false,view);
            finish(exact);finish(backlog);
            require(setof(oracle.states)==setof(exact.current),"Sliced exact support differs from exhaustive rules");
            require(setof(oracle.states)==setof(backlog.active),"Drained backlog differs from exhaustive rules");
            require(exact.publish(published,now()+5.)&&setof(published.states)==setof(oracle.states),"Exact publication mismatch");
            require(backlog.publish(published,now()+5.)&&setof(published.states)==setof(oracle.states),"Backlog publication mismatch");
            require(backlog.stored()==backlog.active.size(),"Drained accounting mismatch");
            if(truth.turn==side){
                move_pool(oracle,move);exact.append(true,move);backlog.append(true,move);
                // Leave every own action pending until its observation arrives.
            }
            truth=::apply(truth,parse_move(move));
        }
    }
}
void moving_endpoint_and_archive(){
    Pool oracle(false,1000000),published(false,1000000);
    ExactSupport exact(false,1000000);DeferredSupport backlog(false,1000000);
    State truth=oracle.states.front();
    auto observe_all=[&](){auto view=observation(truth,false);observe_pool(oracle,view);
        exact.append(false,view);backlog.append(false,view);};
    observe_all();truth=::apply(truth,parse_move("e2e4"));observe_all();
    // Interrupt inside a branch, append more private history, and catch up.
    exact.advance(now()+5.,5);backlog.advance(now()+5.,5,true);
    auto before=published.states;
    require(!exact.publish(published,now()-1.)&&published.states==before,"Expired publication changed live pool");
    move_pool(oracle,"d7d5");exact.append(true,"d7d5");backlog.append(true,"d7d5");
    truth=::apply(truth,parse_move("d7d5"));observe_all();
    truth=::apply(truth,parse_move("e4d5"));observe_all();
    finish(exact);finish(backlog);
    require(setof(exact.current)==setof(oracle.states),"Exact published stale operation cursor");
    require(setof(backlog.active)==setof(oracle.states),"Archived branch skipped private events");
    require(backlog.archived_emissions>0,"No older branch completed");

    // Force a small active target, then drain saved alternatives. Targets here
    // are fault injection only; the scored protocol fixes 1000/30.
    DeferredSupport bounded(false,1000000);bounded.target=1;bounded.minimum=1;
    State start=Pool(false,100).states[0];bounded.append(false,observation(start,false));
    bounded.append(false,observation(::apply(start,parse_move("e2e4")),false));
    bounded.advance(now()+5.);
    require(bounded.active.size()==1&&!bounded.complete(),"Foreground did not defer alternatives");
    auto retained=bounded.active;finish(bounded);
    require(bounded.active.size()>retained.size(),"Deferred alternatives were lost");
    require(setof(bounded.active).size()==bounded.active.size(),"Duplicate current worlds published");
}
void failures_and_clock(){
    ExactSupport limited(false,1);State start=limited.current[0];
    limited.append(false,observation(start,false));finish(limited);
    limited.append(false,observation(::apply(start,parse_move("e2e4")),false));
    limited.advance(now()+5.);
    require(limited.capacity_blocked&&!limited.complete()&&!limited.empty(),"Capacity mislabeled as contradiction");
    auto cursor=limited.cursor,input=limited.input,child=limited.child;
    limited.advance(now()-1.);
    require(cursor==limited.cursor&&input==limited.input&&child==limited.child,"Expired slice consumed a branch");
    limited.capacity=1000000;finish(limited);
    require(!limited.current.empty(),"Resuming capacity stall lost support");

    ExactSupport impossible(true,100);DeferredSupport empty_archive(true,100);
    impossible.append(false,std::string(64,'?'));empty_archive.append(false,std::string(64,'?'));
    finish(impossible);finish(empty_archive);
    require(impossible.empty()&&empty_archive.empty(),"Exhaustive contradiction not recognized");

    for(int mode:{1,2}){
        Options opt;opt.adaptive=true;opt.preservation=mode;opt.rounds=2;opt.worlds=4;opt.parallel=false;
        Agent bot(false,opt,true);State board=bot.belief.states[0];
        bot.observe(observation(board,false));board=::apply(board,parse_move("e2e4"));
        bot.observe(observation(board,false));bot.choose(180.);
        require(!bot.depleted&&bot.reductions==0,"Independent storage went through lossy controller");
        require(bot.last_metrics.fields.at("preservationPublished")=="true","Agent omitted current endpoint");
        bot.record_move(parse_move("d7d5"));board=::apply(board,parse_move("d7d5"));
        bot.observe(observation(board,false));board=::apply(board,parse_move("e4d5"));
        bot.observe(observation(board,false));bot.choose(180.);
        require(!bot.depleted&&bot.reductions==0,"Independent storage continuation failed");
        for(const auto& state:bot.belief.states)require(observation(state,false)==observation(board,false),"Stale belief reached search");
        bot.record_move(parse_move("d8d5"));board=::apply(board,parse_move("d8d5"));
        bot.observe(observation(board,false));board=::apply(board,parse_move("b1c3"));
        bot.observe(observation(board,false));bot.choose(.01);
        require(bot.last_metrics.fields.at("fallback")=="true","Tiny clock did not use legal emergency action");
    }
}
}
int main(){initialize();try{equality();moving_endpoint_and_archive();failures_and_clock();
    std::cout<<"Preservation tests passed\n";
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
