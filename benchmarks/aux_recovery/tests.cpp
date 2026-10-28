#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
void require(bool b,const char* message){if(!b)throw std::runtime_error(message);}
int main(){initialize();try{
    Pool initial(true,10000);auto state=initial.states[0];auto view=observation(state,true);
    BudgetModel model(true,1);model.begin(10,now()+1);model.update({}, {view});
    AuxRecovery transfer;transfer.clear_turn();
    auto states=transfer.prepare(model,view,true,10,now()+1,10000);
    require(states.size()==1&&states[0]==state,"Failed exact initial transfer");
    auto check_rejected=[&](BudgetModel bad,std::string v,const char* reason){
        AuxRecovery a;a.clear_turn();auto candidate=a.prepare(bad,v,true,10,now()+1,10000);
        require(candidate.empty()&&a.reason==reason,"Invalid endpoint accepted");
    };
    auto stale=model;stale.completed_serial--;check_rejected(stale,view,"stale-endpoint");
    auto unfinished=model;unfinished.last_update_complete=false;check_rejected(unfinished,view,"stale-endpoint");
    auto invalid=model;invalid.invalidate();check_rejected(invalid,view,"invalid-model");
    auto pending=model;pending.pending=true;check_rejected(pending,view,"wrong-phase");
    auto bad_mass=model;bad_mass.weights.begin()->second=.4;check_rejected(bad_mass,view,"invalid-total-mass");
    check_rejected(model,std::string(64,'?'),"observation-mismatch");
    AuxRecovery expired;expired.clear_turn();
    require(expired.prepare(model,view,true,10,now()-.1,10000).empty(),"Expired transfer accepted");
    // Disabled mode remains depleted even when the auxiliary tracker is valid.
    Options off;off.adaptive=true;off.budget_model=true;off.parallel=false;off.rounds=2;off.worlds=16;
    Agent baseline(true,off,true);baseline.depleted=true;baseline.observe(view);baseline.choose(20);
    require(baseline.depleted,"Disabled mode restored support");
    // Enabled transfer commits the current endpoint and continues through an
    // actual own move, its immediate observation, then the opponent's move.
    auto enabled=off;enabled.aux_recovery=true;Agent agent(true,enabled,true);
    agent.depleted=true;agent.observe(view);agent.choose(20);
    require(!agent.depleted&&agent.aux_rescue.committed&&agent.aux_rescue.commits==1,"Agent did not recover");
    require(agent.belief.started&&!agent.belief.pending,"Committed wrong phase");
    auto ours=parse_move("e2e4");agent.record_move(ours);state=::apply(state,ours);
    agent.observe(observation(state,true));state=::apply(state,parse_move("e7e5"));
    agent.observe(observation(state,true));agent.choose(20);
    require(!agent.depleted&&!agent.aux_rescue.committed&&agent.belief.started&&!agent.belief.pending,"Continuation phase failed");
    for(auto& s:agent.belief.states)require(observation(s,true)==observation(state,true)&&s.turn,"Stale support after continuation");
    require(agent.budget_model.completed_serial==agent.budget_model.update_serial,"Incomplete model history");
    // A rejected transfer leaves the original main support untouched.
    Agent refused(true,enabled,true);refused.budget_model.invalidate();refused.depleted=true;
    auto prior=refused.belief.states;refused.observe(view);refused.choose(20);
    require(refused.depleted&&refused.belief.states==prior&&!refused.aux_rescue.committed,"Rejected transfer changed pool");
    std::cout<<"Atomic transfer, phase/endpoint/mass rejection, disabled path and private continuation passed\n";
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
