#include "belief.cpp"
#include "adaptive.hpp"
#include "frontier.hpp"
int main(int argc,char** argv) {
    if(argc!=4) return 2;
    obscuro::Recall recall;
    std::vector<std::unique_ptr<obscuro::Evaluator>> evaluators;
    obscuro::RNG rng(1);
    obscuro::Search search(true,recall,evaluators,rng);
    frontier::restore(search,argv[1],std::string(argv[2])=="cold");
    frontier::trace(search,argv[3]);
}
