// This adapter drives both frozen and experimental Agents with identical
// private observations and recorded own moves. It receives no hidden board.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(int argc, char** argv) {
    initialize();
    try {
        if (argc!=2) throw std::runtime_error("Expected engine path");
        int side,rounds; size_t worlds; uint64_t seed;
        std::cin>>side>>rounds>>worlds>>seed;
        Options opt; opt.engine=argv[1]; opt.adaptive=true;opt.budget_model=true; opt.parallel=false;
        opt.rounds=rounds; opt.worlds=worlds; opt.seed=seed;
        Agent agent(side,opt);
        std::string line; std::getline(std::cin,line);
        while (std::getline(std::cin,line)) {
            if (line.rfind("observe ",0)==0) agent.observe(line.substr(8));
            else if (line.rfind("move ",0)==0) agent.record_move(parse_move(line.substr(5)));
            else if (line=="solve") {
                auto move=agent.choose(180.0);
                agent.last_metrics.text("move",uci(move));
                std::cout<<agent.last_metrics.json()<<std::endl;
            } else if (!line.empty()) throw std::runtime_error("Invalid replay command");
        }
    } catch (const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
