#include <algorithm>
#include <cassert>
#include <cmath>
#include <vector>

using Vec=std::vector<double>;
struct Info {};
#include "moments.inc"

int main() {
    auto near=[](double a, double b){assert(std::abs(a-b)<1e-12);};
    Info info;
    RootOpportunity risky(&info), repeated(&info), offset(&info);
    risky.add({.25,0.},3.);
    risky.add({-.75,0.},1.);
    risky.add({-1.,1.},0.);
    for(int i=0;i<3;++i) repeated.add({.25,0.},1.);
    repeated.add({-.75,0.},1.);
    offset.add({-.25,-.5},3.);
    offset.add({-.5,.25},1.);
    const Vec zero{0.,0.};
    auto debited=risky.adjusted(zero);
    near(debited[0],-4*.5*.10546875);
    near(debited[1],-4*.5*.01171875);
    assert(risky.leader_changed);
    for(auto* other:{&offset,&repeated}){
        auto v=other->adjusted(zero);
        for(int a=0;a<2;++a) near(debited[a],v[a]);
    }
    RootOpportunity fixed(&info);
    assert(fixed.adjusted(zero)==zero);
    fixed.add({.25,-.5},2.);
    assert(fixed.adjusted(zero)==zero);
    fixed.add({.75,0.},3.);
    assert(fixed.adjusted(zero)==zero);
}
