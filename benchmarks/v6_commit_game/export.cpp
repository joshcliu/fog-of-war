#include "belief.cpp"
#include "adaptive.hpp"
#include "frontier.hpp"

int main(int argc,char** argv) {
    if(argc!=3)return 2;
    obscuro::Recall recall;
    std::vector<std::unique_ptr<obscuro::Evaluator>> evaluators;
    obscuro::RNG rng(1);
    obscuro::Search search(true,recall,evaluators,rng);
    frontier::restore(search,argv[1],false);
    search.hard_deadline=obscuro::infinity;
    std::vector<bool> stable(search.actual->actions.size(),true);
    for(int pass=1;pass<=64;++pass){
        search.iteration();
        if(pass>=32)for(size_t a=0;a<stable.size();++a)
            stable[a]=stable[a]&&search.actual->rm.strategy[a]>0;
    }
    auto policy=obscuro::purified(search.actual->rm.strategy,stable,search.pmax==0);
    std::cout<<std::setprecision(17);
    for(double p:policy)std::cout<<p<<" ";
    std::cout<<'\n';
    frontier::dump(search,argv[2]);
}
