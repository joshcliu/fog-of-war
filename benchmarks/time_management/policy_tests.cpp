#include "belief.cpp"
#include "adaptive.hpp"
#include <limits>
using namespace obscuro;
void require(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}
int main() {
    initialize();
    try {
        for (auto entry : {std::pair<double,double>{300,3.8}, {180,2.6},
                           {60,1.4}, {20,1.0}, {5,1.0}, {1000,4.0}})
            require(std::abs(clock_search_request(true,4,entry.first,2)-entry.second)<1e-12,
                    "Clock formula example");
        require(clock_search_request(true,4,0,0)==.1,"Zero-increment floor");
        require(clock_search_request(true,1,180,2)==1,"Configured ceiling");
        require(clock_search_request(false,3,180,2)==3,"Fixed policy changed");
        for (double bad : {-1.0, std::numeric_limits<double>::infinity(),
                           std::numeric_limits<double>::quiet_NaN()}) {
            bool rejected=false;
            try { clock_search_request(true,4,bad,2); }
            catch (const std::invalid_argument&) { rejected=true; }
            require(rejected,"Invalid clock accepted");
        }
        for (double remaining : {0.0,.001,.02}) {
            Options opt; opt.adaptive=true; opt.clock_policy=true;
            opt.seconds=4; opt.parallel=false; opt.worlds=16;
            Agent agent(true,opt,true);
            auto state=agent.belief.states[0];
            agent.observe(observation(state,true));
            auto move=agent.choose(remaining);
            auto legal=actions(state);
            require(std::any_of(legal.begin(),legal.end(),[&](Move m){return uci(m)==uci(move);}),
                    "Illegal emergency fallback");
            require(agent.fallbacks==1 && agent.search->iterations==0,
                    "Emergency clock performed search");
            require(std::stod(agent.last_metrics.fields.at("effectiveSearchSeconds"))==0,
                    "Emergency search budget was nonzero");
        }
        Options opt; opt.adaptive=true; opt.clock_policy=true; opt.seconds=4;
        opt.parallel=false; opt.worlds=16; opt.rounds=4;
        Agent agent(true,opt,true); agent.increment=0;
        agent.observe(observation(agent.belief.states[0],true));
        agent.choose(5.0);
        double effective=std::stod(agent.last_metrics.fields.at("effectiveSearchSeconds"));
        double available=std::stod(agent.last_metrics.fields.at("availableAfterBeliefSeconds"));
        require(effective>0 && effective<=available*.5 && effective<=.1,
                "Low-clock budget bypassed controller");
        std::cout << "Clock formula, fixed default, invalid input, emergency fallback and budget clipping passed\n";
    } catch (const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
