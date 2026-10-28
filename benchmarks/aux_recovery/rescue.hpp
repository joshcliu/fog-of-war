// Opt-in transfer of a completely processed private posterior. No new states.
#pragma once
#include "budget_model.hpp"

namespace obscuro {
struct AuxRecovery {
    bool attempted=false,eligible=false,committed=false,main_was_depleted=false;
    size_t states=0;int commits=0,integrity_errors=0;
    double start=0,deadline=0,allowance=0,seconds=0,overrun=0;
    std::string reason;
    void clear_turn(){
        attempted=eligible=committed=main_was_depleted=false;states=0;
        start=deadline=allowance=seconds=overrun=0;reason="not-needed";
    }
    std::vector<State> reject(const std::string& why,bool integrity=false){
        reason=why;if(integrity)integrity_errors++;return {};
    }
    std::vector<State> prepare(const BudgetModel& model,const std::string& view,
            bool side,double turn_budget,double turn_end,size_t capacity){
        attempted=main_was_depleted=true;start=now();reason="ineligible";
        allowance=std::max(0.,std::min({.10,.05*turn_budget,turn_end-start-.05}));
        deadline=start+allowance;
        if(!model.valid||model.weights.empty())return reject("invalid-model");
        if(!model.last_update_complete||model.completed_serial!=model.update_serial)
            return reject("stale-endpoint");
        if(!model.started||model.pending||view.empty())return reject("wrong-phase");
        if(model.weights.size()>std::min(size_t(4096),capacity))return reject("oversize",true);
        if(allowance<=0)return reject("no-allowance");
        eligible=true;std::vector<State> prepared;double total=0;
        std::vector<std::string> expected;
        try{
            check_time(deadline);Evidence evidence(view,side);
            prepared.reserve(model.weights.size());
            for(auto& [state,weight]:model.weights){
                check_time(deadline);
                if(!std::isfinite(weight)||weight<=0)return reject("invalid-weight",true);
                if(state.turn!=side||!evidence.matches(state))return reject("observation-mismatch",true);
                std::vector<std::string> legal;
                for(auto move:actions(state))legal.push_back(uci(move));
                std::sort(legal.begin(),legal.end());
                if(legal.empty())return reject("empty-actions",true);
                if(prepared.empty())expected=legal;
                else if(legal!=expected)return reject("action-mismatch",true);
                total+=weight;prepared.push_back(state);
            }
            check_time(deadline);
            if(std::abs(total-1.)>1e-8)return reject("invalid-total-mass",true);
            reason="prepared";return prepared;
        }catch(const Deadline&){return reject("deadline");}
    }
    void commit(size_t count){committed=true;commits++;states=count;reason="committed";}
    void finish(){
        if(!attempted)return;
        seconds=now()-start;
        // An ineligible path has no timed state-transfer work to complete.
        overrun=eligible?std::max(0.,now()-deadline):0;
    }
    Metrics metrics() const {
        Metrics m;m.flag("auxRecoveryEnabled",true);m.flag("auxRecoveryAttempted",attempted);
        m.flag("auxRecoveryEligible",eligible);m.flag("auxRecoveryCommitted",committed);
        m.flag("mainDepletedBeforeAuxRecovery",main_was_depleted);
        m.set("auxRecoveryCommits",commits);m.set("auxRecoveryStates",states);
        m.set("auxRecoveryIntegrityErrors",integrity_errors);
        m.set("auxRecoverySeconds",seconds);m.set("auxRecoveryAllowanceSeconds",allowance);
        m.set("auxRecoveryOverrunSeconds",overrun);m.text("auxRecoveryReason",reason);return m;
    }
};
}
