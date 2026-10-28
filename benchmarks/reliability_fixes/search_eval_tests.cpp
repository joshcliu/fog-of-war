// Build only on Sketch5, against the isolated patched native include directory.
#define FOW_RELIABILITY_TESTS
#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>
using namespace obscuro;

void require_reliability(bool condition,const std::string& message) {
    if(!condition)throw std::runtime_error(message);
}

void castling_terminal_leaf(const std::string& engine) {
    // Ba5 checks Ke1. FoW O-O escapes and Rf1 then gives orthodox mate:
    // Qe5 covers e8/e7/g7, Nh6 covers g8, Rf1 covers f7.
    State parent=from_fen("5k2/8/7N/b3Q3/8/8/8/4K2R w K - 0 1");
    auto legal=actions(parent);size_t castle=legal.size();std::vector<State> children;
    for(size_t i=0;i<legal.size();i++) {
        if(uci(legal[i])=="e1g1")castle=i;
        children.push_back(::apply(parent,legal[i]));
    }
    require_reliability(castle<legal.size(),"Fixture has no FoW castle");
    require_reliability(!terminal(parent)&&!terminal(children[castle]),"Fixture must remain nonterminal under native FoW rules");
    require_reliability(attacked(parent,4,false),"Fixture must prohibit orthodox castling out of check");
    require_reliability(attacked(children[castle],61,true),"Castling rook must check Black");
    // Prove the old failure first, using the actual pinned Stockfish process.
    Evaluator legacy(engine);bool reproduced=false;
    try{legacy.children(parent,legal,children,now()+10.);}
    catch(const std::runtime_error& e){reproduced=std::string(e.what())=="Empty castling evaluation";}
    require_reliability(reproduced,"Legacy empty-PV castling failure was not reproduced");
    Evaluator fixed(engine);fixed.reliability_fixes=true;
    auto values=fixed.children(parent,legal,children,now()+10.);
    require_reliability(values.size()==legal.size()&&values[castle]>.999,"Orthodox mate score was not preserved as bounded leaf value");
    require_reliability(fixed.orthodox_terminal_fallbacks==1,"Expected one explicit orthodox terminal fallback");
    require_reliability(!terminal(children[castle]),"Evaluation must not mutate native terminal classification");
    auto again=fixed.children(parent,legal,children,now()+10.);
    require_reliability(values==again&&fixed.orthodox_terminal_fallbacks==1,"Cached approximation changed/repeated engine work");
}

void interrupted_iteration_and_next_turn() {
    Options options;options.adaptive=true;options.parallel=false;options.rounds=4;
    options.worlds=4;options.seconds=.02;options.reliability_fixes=true;
    Agent agent(true,options,true);State board=agent.belief.states[0];
    agent.observe(observation(board,true));
    // First iteration completes, second expires after updating our CFR pass.
    agent.search->test_abort_iteration=1;
    Move chosen=agent.choose(180.);
    auto legal=actions(board);
    require_reliability(std::any_of(legal.begin(),legal.end(),[&](Move m){return uci(m)==uci(chosen);}),"Rescued policy returned an illegal move");
    require_reliability(agent.last_metrics.fields.at("fallback")=="false","Deadline discarded the completed searched policy");
    require_reliability(!agent.search->reuse_valid,"Partial iteration incorrectly left reuse valid");
    require_reliability(agent.search->completed_policy_iterations==1,"Saved policy did not come from the last full iteration");
    require_reliability(agent.last_metrics.fields.at("finalPolicyRescued")=="true","Missing rescued-policy audit");
    require_reliability(agent.search->actual->rm.strategy!=agent.search->completed_strategy,"Fault must leave a different incomplete root policy");
    auto played=purified(agent.search->completed_strategy,agent.search->completed_support,agent.search->completed_pmax==0.);
    size_t at=0;while(at<agent.search->actual->actions.size()&&uci(agent.search->actual->actions[at])!=uci(chosen))at++;
    require_reliability(at<played.size()&&played[at]>0,"Move is outside the last complete policy support");
    // Match the normal own-action/two-observation protocol; invalid tree state
    // is discarded at the next call rather than on the expired return path.
    agent.record_move(chosen);board=::apply(board,chosen);agent.observe(observation(board,true));
    auto replies=actions(board);bool found=false;
    for(auto reply:replies){auto next=::apply(board,reply);if(!terminal(next)){board=next;found=true;break;}}
    require_reliability(found,"Fixture has no continuing opponent reply");
    agent.observe(observation(board,true));agent.choose(180.);
    require_reliability(agent.search->test_abort_iteration==-1,"Next decision reused the invalid search object");
    require_reliability(agent.search->reuse_valid&&agent.last_metrics.fields.at("fallback")=="false","Fresh next-turn search did not complete");
}

void final_bookkeeping_deadline() {
    for(bool fixed:{false,true}) {
        Options options;options.adaptive=true;options.parallel=false;options.rounds=2;
        options.worlds=4;options.seconds=.02;options.reliability_fixes=fixed;
        Agent agent(true,options,true);auto board=agent.belief.states[0];
        agent.observe(observation(board,true));agent.search->test_expire_finalization=true;
        agent.choose(180.);
        require_reliability(agent.last_metrics.fields.at("fallback")==std::string(fixed?"false":"true"),
                            "Final bookkeeping deadline did not distinguish legacy fallback from rescue");
        if(fixed){
            require_reliability(agent.search->completed_policy_iterations>=2,"No completed work before finalization timeout");
            require_reliability(!agent.search->reuse_valid,"Failed final bookkeeping left reuse valid");
            require_reliability(agent.last_metrics.fields.at("finalPolicyRescued")=="true","Finalization rescue was not audited");
        }
    }
}

void construction_deadline_and_next_turn() {
    for(bool fixed:{false,true}) {
        Options options;options.adaptive=true;options.parallel=false;options.rounds=2;
        options.worlds=4;options.seconds=.02;options.reliability_fixes=fixed;
        Agent agent(true,options,true);State board=agent.belief.states[0];
        agent.observe(observation(board,true));
        auto sentinel=std::make_pair(Hist(0),std::string("construction-timeout-sentinel"));
        agent.recall.append(sentinel.first,sentinel.second);
        auto* interrupted=agent.search.get();agent.search->test_expire_construction=true;
        Move chosen=agent.choose(180.);auto legal=actions(board);
        require_reliability(std::any_of(legal.begin(),legal.end(),[&](Move m){return uci(m)==uci(chosen);}),
                            "Construction deadline returned an illegal fallback");
        require_reliability(agent.last_metrics.fields.at("fallback")=="true","Construction deadline unexpectedly returned a searched policy");
        if(!fixed) {
            require_reliability(!agent.search->test_expire_construction,"Legacy cleanup failed to replace the expired search");
            require_reliability(!agent.recall.links.count(sentinel),"Legacy recall cleanup changed");
            continue;
        }
        require_reliability(agent.search.get()==interrupted&&agent.search->test_expire_construction,
                            "Construction deadline destroyed the expired search");
        require_reliability(!agent.search->reuse_valid&&!agent.search->completed_policy_available,
                            "Incomplete construction retained a reusable search or usable policy");
        require_reliability(!agent.search->roots.empty(),"Fault must leave owned construction state to clean up later");
        require_reliability(agent.recall.links.count(sentinel),"Construction deadline pruned recall after expiry");
        require_reliability(agent.last_metrics.fields.at("searchCleanupDeferred")=="true"&&
                            agent.last_metrics.fields.at("searchReuseValid")=="false","Deferred cleanup was not audited");
        agent.record_move(chosen);board=::apply(board,chosen);agent.observe(observation(board,true));
        auto replies=actions(board);bool found=false;
        for(auto reply:replies){auto next=::apply(board,reply);if(!terminal(next)){board=next;found=true;break;}}
        require_reliability(found,"Construction fixture has no continuing opponent reply");
        agent.observe(observation(board,true));agent.choose(180.);
        require_reliability(!agent.search->test_expire_construction,"Next funded decision reused incomplete construction");
        require_reliability(agent.search->reuse_valid&&agent.last_metrics.fields.at("fallback")=="false",
                            "Fresh search after construction timeout did not complete");
    }
}

int main(int argc,char** argv) {
    try {
        initialize();if(argc!=2)throw std::runtime_error("Expected pinned Stockfish 14 path");
        castling_terminal_leaf(argv[1]);interrupted_iteration_and_next_turn();final_bookkeeping_deadline();
        construction_deadline_and_next_turn();
        std::cout<<"Legacy castling empty PV, bounded terminal approximation, policy rescue, deferred construction cleanup and next-turn resets passed\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
