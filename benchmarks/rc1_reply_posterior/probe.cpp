// Reconstruct the current exact board support and weight only the last hidden transition.
#include "belief.cpp"
#include "runtime.hpp"
#include "frozen_policy.hpp"

using obscuro::Metrics;
using Weights = std::array<double,3>;

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

Metrics forecast(Pool& pool, const std::string& view, const std::vector<double>& odds,
                 const std::vector<double>& head) {
    require(pool.started && !pool.pending && !pool.overflow_updates, "expected an exact opponent transition");
    for (const auto& s : pool.states) require(s.turn != pool.side, "wrong side");
    Metrics row;
    row.set("parents", pool.states.size());
    const Evidence evidence(view.c_str(), pool.side);
    std::unordered_map<State,Weights,Hash> mass;
    size_t edges=0;
    std::map<std::string,std::array<double,2>> replies;
    const auto start=Clock::now();
    for (const State& parent : pool.states) {
        const auto menu=obscuro::actions(parent);
        if (menu.empty()) continue;
        // Evaluate the policy only for parents with a compatible successor. Its
        // normalizer still includes EVERY legal reply, including incompatible ones.
        std::vector<std::pair<size_t,State>> compatible;
        for (size_t i=0; i<menu.size(); ++i) {
            auto child=::apply(parent,menu[i]);
            if (child.halfmove<100 && survived(child,parent.turn) && evidence.matches(child))
                compatible.emplace_back(i,std::move(child));
        }
        if (compatible.empty()) continue;
        const auto p=policy(observation(parent,parent.turn),parent.turn,menu,odds.data(),head.data());
        require(std::abs(std::accumulate(p.begin(),p.end(),0.)-1.)<1e-9, "invalid move likelihoods");
        for (const auto& [i,child] : compatible) {
            auto& w=mass[child];
            w[0]=1.; w[1]+=1./menu.size(); w[2]+=p[i]; ++edges;
            auto& reply=replies[uci(menu[i])];
            reply[0]+=1./menu.size(); reply[1]+=p[i];
        }
    }
    const auto weighted=Clock::now();
    require(!fb_observe(&pool,view.c_str(),0.),"native observation failed");
    require(mass.size()==pool.states.size() && !pool.overflow_updates, "support mismatch");
    Weights total{};
    const auto legal=obscuro::actions(pool.states.front());
    std::vector<Weights> danger(legal.size());
    for (const State& s : pool.states) {
        const auto& w=mass.at(s);
        for (size_t j=0;j<w.size();++j) total[j]+=w[j];
        for (size_t i=0;i<legal.size();++i) {
                State child=::apply(s,legal[i]);
                if (!(child.pieces[5]&child.colors[!pool.side]) || survived(child,pool.side)) continue;
                for (size_t j=0;j<w.size();++j) danger[i][j]+=w[j];
            }
    }
    row.set("worlds",mass.size()); row.set("edges",edges);
    row.set("weightMs",std::chrono::duration<double,std::milli>(weighted-start).count());
    Metrics moves;
    for (size_t i=0;i<legal.size();++i) {
        for (size_t j=0;j<3;++j) {
            require(total[j]>0 && danger[i][j]>=0 && danger[i][j]<=total[j]+1e-7,"invalid risks");
            danger[i][j]/=total[j];
        }
        moves.fields[uci(legal[i])]=obscuro::array_json({danger[i][0],danger[i][1],danger[i][2]});
    }
    row.fields["moves"]=moves.json();
    Metrics last;
    for (const auto& [reply,w]:replies)
        last.fields[reply]=obscuro::array_json({w[0]/total[1],w[1]/total[2]});
    row.fields["hiddenReplies"]=last.json();
    return row;
}

int main(int argc,char** argv) {
    try {
        require(argc==4,"expected side seed weights"); initialize();
        const std::string side=argv[1]; require(side=="white" || side=="black","bad side");
        Pool pool(side=="white",4000000);
        pool.overflow_seed=std::stoull(argv[2]); pool.overflow_sample=262144;
        std::vector<double> odds(4096),head(1620);
        std::ifstream input(argv[3]);
        for (auto* v : {&odds,&head}) for (auto& x:*v) require(bool(input>>x),"weights truncated");
        std::string line;
        while (std::getline(std::cin,line)) {
            if (line.rfind("move ",0)==0) require(!fb_move(&pool,line.c_str()+5),"private move failed");
            else if (line.rfind("observe ",0)==0) require(!fb_observe(&pool,line.c_str()+8,0.),"private view failed");
            else if (line.rfind("query ",0)==0) std::cout<<forecast(pool,line.substr(6),odds,head).json()<<'\n';
            else if (line=="count") std::cout<<pool.states.size()<<'\n';
            else throw std::runtime_error("unknown input");
        }
    } catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
