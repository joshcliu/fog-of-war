#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
void require(bool b,const char* message){if(!b)throw std::runtime_error(message);}
void equal(const StateWeights& a,const StateWeights& b){
    require(a.size()==b.size(),"Posterior cardinality mismatch");double sum=0;
    for(auto& [s,w]:a){require(b.count(s)&&std::abs(w-b.at(s))<1e-12,"Trajectory mass mismatch");require(std::isfinite(w)&&w>=0,"Invalid mass");sum+=w;}
    require(std::abs(sum-1)<1e-12,"Mass not normalized");
}
int main(){initialize();try{
    for(bool side:{false,true})for(bool policy:{false,true}){
        BudgetModel m(side,17);m.use_policy=policy;ModeledBelief exact(side,17);exact.use_policy=policy;exact.limit=4096;
        Pool p(side,1000);auto board=p.states[0];std::optional<Move> own;std::vector<std::string> views;
        // Every own turn receives all intervening observations in order. The
        // exact small-tree tracker has no cap/deadline and must match weights.
        for(std::string move:{"e2e4","e7e5","g1f3","b8c6"}){
            auto view=observation(board,side);views.push_back(view);
            if(board.turn==side){
                m.begin(10,now()+1);m.update(own,views);
                if(own)exact.move(*own);for(auto& v:views)exact.observe(v);
                equal(m.weights,exact.weights);require(m.valid&&!m.pending,"Wrong private endpoint");
                require(m.spent<=m.allowance+.005&&m.max_overrun<=.005,"Nested allowance violated");
                own=parse_move(move);views.clear();
            }
            board=::apply(board,parse_move(move));
        }
    }
    BudgetModel m(true,1);Pool p(true,1000);auto board=p.states[0];StateWeights merged;
    m.add(merged,board,.2);m.add(merged,board,.3);require(merged.size()==1&&std::abs(merged.at(board)-.5)<1e-12,"Merging did not sum paths");
    m.begin(10,now()-1);m.update({}, {observation(board,true)});
    require(!m.valid&&m.weights.empty()&&m.skipped,"Expired posterior exposed");
    m.begin(10,now()+1);m.reseed(p);require(m.valid&&m.seeded&&m.started==p.started&&m.pending==p.pending,"Reseed phase mismatch");
    m.invalidate();m.begin(0,now()+1);m.reseed(p);require(!m.valid&&m.weights.empty(),"Unbudgeted reseed");
    BudgetModel scratch(false,2);scratch.scratch_limit=1;scratch.started=true;
    auto child=::apply(board,parse_move("e2e4"));scratch.begin(10,now()+1);scratch.update({}, {observation(child,false)});
    require(scratch.aborted&&scratch.reason=="scratch"&&!scratch.valid&&scratch.weights.empty(),"Scratch abort retained prefix");
    for(size_t limit:{size_t(256),size_t(4096)}){
        BudgetModel a(true,3);a.limit=limit;StateWeights many;
        for(size_t i=0;i<limit+50;i++){State s=board;s.fullmove=int(i)+1;many[s]=double(i+1);}
        a.compress(many,now()+1);double sum=0;for(auto& [s,w]:many)sum+=w;
        require(many.size()<=limit&&std::abs(sum-1)<1e-10,"Resampling count/mass incorrect");
    }
    for(double r:{180.,20.,2.,.2})for(double inc:{2.,.05,0.}){
        double b=BudgetModel::turn_budget(r,inc);BudgetModel a(true,4);a.begin(b,now()+.35*b);
        require(a.allowance<=.25&&a.allowance<=.10*b&&a.allowance>=0,"Clock clipping invalid");
    }
    // No restoration path: the new auxiliary model never receives a mutable
    // main pool. Force an empty main belief and a healthy model in the agent.
    Options o;o.adaptive=true;o.budget_model=true;o.rounds=1;o.parallel=false;
    Agent agent(true,o,true);agent.depleted=true;agent.observe(observation(board,true));agent.choose(20);
    require(agent.depleted&&agent.last_metrics.fields.at("modelRecoveries")=="0","Model restored main pool");
    auto original_rng=agent.rng;agent.budget_model.begin(10,now()+1);agent.budget_model.update({},{});
    require(agent.rng()==original_rng(),"Filtering consumed search RNG");
    std::cout<<"Analytic private histories, mass, cap, deadlines, phase, isolation and no-restoration checks passed\n";
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
