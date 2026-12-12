#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;

int main() {
    initialize();
    Pool p(true,100);
    State a=p.states.at(0), b=apply(a,parse_move("d2d4"));
    // Joint root probabilities .2, .2, .3, .3. Last root is outside our information set.
    std::vector<Group> g(2);
    for (size_t i=0;i<4;i++) {
        auto n=std::make_shared<Node>();
        n->board=i<2?a:b;
        n->histories[1]=i==3?2:1;
        g[i/2].roots.emplace_back(n);
    }
    g[0].prior=.4;g[1].prior=.6;
    g[0].chance=g[1].chance={.5,.5};
    OpeningPosterior opening;
    opening.key="fixture";
    opening.tables[opening.key]={{to_fen(a),1.}};
    opening.adjust(g,true,1,0.);
    auto close=[](double actual,double expected){if(std::abs(actual-expected)>1e-10) throw std::runtime_error("Wrong posterior mass");};
    close(g[0].prior*g[0].chance[0],.275);
    close(g[0].prior*g[0].chance[1],.275);
    close(g[1].prior*g[1].chance[0],.15);
    close(g[1].prior*g[1].chance[1],.3);
    close(opening.transfer,.15);
    opening.tables[opening.key]={{"absent",1.}};
    opening.adjust(g,true,1,0.);
    close(opening.transfer,0.);
    close(g[0].prior,.55);
    opening.key="absent";
    opening.adjust(g,true,1,0.);
    if(opening.matched) throw std::runtime_error("Unknown history matched");
}

