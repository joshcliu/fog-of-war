#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;

int main() {
    initialize();
    PRM rm(2,1), reference(2,1);
    Vec raw;
    ResponseCounts counts;
    // With fixed support the free component must remain exactly native.
    for (unsigned i=0;i<4;++i) {
        Vec u=i%2?Vec{.3,.4}:Vec{.01,.95};
        reference.observe(u);
        observe_reply(rm,raw,0,u,u,1.,&counts);
        if (reference.strategy!=raw) return 2;
        const double expected=i%2 ? (1.+2.*raw[0])/3. : raw[0];
        if (std::abs(rm.strategy[0]-expected)>1e-12) return 3;
    }
    if (counts.rejected!=2 || counts.updates!=2 || counts.moved!=2) return 4;
    int side,last,n;
    std::string view,previous;
    while (std::cin>>side>>last>>n>>view>>previous) {
        std::vector<Move> menu;
        for(int i=0;i<n;++i) {
            std::string action;
            if(!(std::cin>>action))return 5;
            menu.push_back(parse_move(action));
        }
        auto probabilities=reply_probabilities(view,previous,last,side,menu);
        for(double p:probabilities)std::cout<<std::setprecision(12)<<p<<" ";
        std::cout<<"\n";
    }
}
