#include "mass_math.hpp"
#include <iostream>
int main(){
    using namespace mass_audit;
    std::vector<Board> boards{{11,12,4},{22,8,2},{33,4,2}};
    std::vector<std::vector<Member>> groups{{{0,false,3}},{{1,true,8}},{{2,false,2}},
                                            {{missing,false,0},{2,false,2}}};
    std::vector<double> priors;
    for(double p:{3.,8.,2.,0.})priors.push_back(.65/4.+.35*p/13.);
    auto e=measure(boards,groups,priors,.35);
    const double tv=12./22.-3./13.;
    if(!close(e.selected,24)||!close(e.stock,15)||!close(e.first_stock,13)||
       !close(e.first_corrected,22)||e.partial!=1||e.rebuilt!=1||e.ignored!=1||
       !close(e.tv_mass,tv)||!close(e.tv_prior,.35*tv))throw std::runtime_error("toy partial loss");
    std::vector<Board> stable{{11,12,1},{22,8,2},{33,4,2}};
    groups[0][0].stock=12;
    auto zero=measure(stable,groups,priors,.35);
    if(zero.partial || !close(zero.tv_prior,0.) || !close(zero.stock,24.))
        throw std::runtime_error("stable toy");
    std::cout<<"partial-and-total-eviction fixture passed\n";
}
