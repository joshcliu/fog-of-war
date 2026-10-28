#define FOW_ANYTIME_TESTS
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
Options options(){Options o;o.adaptive=true;o.anytime_search=true;o.parallel=false;o.rounds=3;o.worlds=8;o.seconds=.02;return o;}
bool legal(const State& state,Move chosen){auto a=actions(state);return std::any_of(a.begin(),a.end(),[&](Move m){return uci(m)==uci(chosen);});}
void publication_atomicity(){
    State state=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    auto a=actions(state);Vec p(a.size(),1./a.size());std::vector<bool> mask(a.size(),false);
    PolicyCheckpoint cp;cp.clear(17);cp.publish(17,a,p,mask,0.,1,1,"solver");
    auto good=cp;auto bad=p;bad[0]=-1.;bool rejected=false;
    try{cp.publish(17,a,bad,mask,0.,2,2,"solver");}catch(const std::runtime_error&){rejected=true;}
    require(rejected&&cp.strategy==good.strategy&&cp.publications==1,"Invalid publish corrupted last policy");
    cp.clear(18);require(!cp.ready(17)&&!cp.ready(18),"New history retained old policy");
}
void roots_and_cfr_interruptions(){
    for(int mode=0;mode<3;mode++){
        Agent a(true,options(),true);State state=a.belief.states[0];a.observe(observation(state,true));
        if(mode==0)a.search->test_abort_root=1;
        if(mode==1)a.search->test_abort_iteration=1;
        if(mode==2)a.search->test_expire_finalization=true;
        Move move=a.choose(180);auto& s=*a.search;const auto& cp=s.policy_checkpoint;
        require(legal(state,move)&&a.last_metrics.fields.at("fallback")=="false","Interrupted search lost its policy");
        require(cp.ready(a.history)&&!s.reuse_valid&&a.last_metrics.fields.at("anytimeRescued")=="true","Missing checkpoint rescue");
        require(cp.iterations==(mode==0?0:mode==1?1:13),"Snapshot includes an unfinished solver iteration");
        if(mode==1)require(cp.strategy!=s.actual->rm.strategy,"Fault did not expose partial mutation");
        auto policy=purified(cp.strategy,cp.stable,cp.pmax==0.);size_t chosen=0;
        while(chosen<cp.actions.size()&&uci(cp.actions[chosen])!=uci(move))chosen++;
        require(chosen<policy.size()&&policy[chosen]>0,"Return was outside the completed policy");
        // Execute the returned action, receive both private observations, and
        // ensure a tainted tree and checkpoint cannot leak into the next turn.
        a.record_move(move);state=::apply(state,move);a.observe(observation(state,true));
        bool found=false;for(auto reply:actions(state)){auto b=::apply(state,reply);if(!terminal(b)){state=b;found=true;break;}}
        require(found,"No continuing reply in test");a.observe(observation(state,true));
        a.choose(180);require(a.search->reuse_valid&&a.search->test_abort_iteration==-1&&
            a.search->test_abort_root==-1&&!a.search->test_expire_finalization,"Invalid tree reused next turn");
        require(a.search->policy_checkpoint.ready(a.history),"New decision has wrong-history checkpoint");
    }
}
void before_first_root(){
    Agent a(true,options(),true);auto state=a.belief.states[0];a.observe(observation(state,true));
    auto* saved=a.search.get();a.search->test_expire_construction=true;Move move=a.choose(180);
    require(legal(state,move)&&a.last_metrics.fields.at("fallback")=="true","Expected legal fallback before any root");
    require(saved==a.search.get()&&!a.search->reuse_valid&&!a.search->policy_checkpoint.ready(a.history),"Early timeout retained stale policy or did immediate cleanup");
}
void no_error_masking(){
    Agent a(true,options(),true);a.observe(observation(a.belief.states[0],true));a.search->test_error_root=true;
    bool failed=false;try{a.choose(180);}catch(const std::runtime_error& e){failed=std::string(e.what())=="Injected non-deadline failure";}
    require(failed,"Anytime mechanism hid a non-deadline defect");
}
void root_aggregate_and_history(){
    // Two indistinguishable black-king locations produce the same white view.
    // Both complete action vectors must contribute before the second publish.
    State first=from_fen("7k/8/8/8/8/8/8/KR6 w - - 0 1");
    State second=from_fen("6k1/8/8/8/8/8/8/KR6 w - - 0 1");
    require(observation(first,true)==observation(second,true),"Bad private fixture");
    Recall recall;std::vector<std::unique_ptr<Evaluator>> eval;eval.push_back(std::make_unique<Evaluator>("",true));
    RNG rng(19);Search search(true,recall,eval,rng,2);search.anytime=true;search.policy_checkpoint.clear(9);
    auto make=[&](State s,double bonus){auto node=search.leaf(s,{0,9});auto a=actions(s);node->info=std::make_shared<Info>(Identity{true,9},a);
        for(size_t i=0;i<a.size();i++){auto child=search.leaf(::apply(s,a[i]),{0,10});child->value=i==0?bonus:0.;node->children.push_back(child);}return Root(node);};
    auto one=make(first,1.);auto two=make(second,-2.);
    search.publish_root(one,9);require(search.policy_checkpoint.strategy.front()==1.,"First completed root unused");
    search.publish_root(two,9);require(search.policy_checkpoint.roots==2&&search.policy_checkpoint.strategy.front()==0.,"Second completed root omitted from provisional policy");
    search.policy_checkpoint.clear(10);require(!search.policy_checkpoint.ready(9),"Cross-turn checkpoint leak");
}
int main(){try{initialize();publication_atomicity();roots_and_cfr_interruptions();before_first_root();no_error_masking();root_aggregate_and_history();
    std::cout<<"Anytime root/CFR/finalization rescue, atomic policy, current history, continuation and error propagation passed\n";
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
