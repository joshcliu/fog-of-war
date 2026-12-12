#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;

int main() {
    initialize();
    State a=Pool(true,1).states.front(), b=apply(a,parse_move("d2d4"));
    std::vector<Group> base(3);
    for (size_t i=0;i<5;++i) {
        auto n=std::make_shared<Node>();
        n->histories[1]=(i==3)?2:1;
        n->board=i<2?a:b;
        base[i/2].roots.emplace_back(n);
        base[i/2].roots.back().alternate=.1*i;
    }
    base[0].prior=.4; base[1].prior=.6; base[2].prior=0.;
    base[0].chance={.25,.75}; base[1].chance={.5,.5}; base[2].chance={1.};
    auto check=[](double x,double y){if(std::abs(x-y)>1e-10)throw std::runtime_error("Wrong joint mass");};
    BehavioralEntry e;
    auto name=e.placement(a), other=e.placement(b);
    e.table["ok"]={{name,.8},{other,.2}};
    auto g=base;
    e.adjust("ok",g,true,1,0.);
    if (!e.applied || !e.matched) return 1;
    // Native .1,.3,.3 are the actual history. The fourth .3 is unrelated.
    check(g[0].prior,.48); check(g[0].chance[0],.25);
    check(g[1].prior*g[1].chance[0],.22); check(g[1].prior*g[1].chance[1],.3);
    check(g[0].alt,.075); check(g[1].alt,(.22*.2+.3*.3)/.52);
    check(g[2].prior,0.); check(g[2].chance[0],1.);
    for (int trial=0;trial<3;++trial) {
        g=base; e.table["missing"]={{other,.5},{"unrepresented",.5}};
        if (trial==2) {g[1].chance={0.,1.};}
        auto original=g;
        e.adjust(trial==0?"unknown":(trial==1?"missing":"ok"),g,true,1,0.);
        if (e.applied) return 2;
        for (size_t j=0;j<g.size();++j)
            if (g[j].prior!=original[j].prior || g[j].chance!=original[j].chance) return 3;
    }
    g=base;e.table["native"]={{name,4./7},{other,3./7}};
    e.adjust("native",g,true,1,0.);
    for (size_t i=0;i<g.size();++i) {
        check(g[i].prior,base[i].prior);
        for (size_t j=0;j<g[i].chance.size();++j) check(g[i].chance[j],base[i].chance[j]);
    }
}
