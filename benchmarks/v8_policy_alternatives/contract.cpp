#include "belief.cpp"
#include "search.hpp"
#include <cassert>
using namespace obscuro;
int main(){
    State a,b,c;
    b.ep=1;c.ep=2;
    Vec p(3),q(3);
    OpeningVotes x(3),y(3);
    x.add(a,2,p);x.add(b,1,p);x.add(c,2,p);
    assert(!x.add(a,0,p));
    y.add(c,2,q);y.add(a,2,q);y.add(b,1,q);
    assert(p==q && p[0]==0 && std::abs(p[2]-2./3.)<1e-9);
    SettledPolicy avg;
    Vec final={.4,.6,0.};
    assert(avg.finish(final)==final);
    avg.add({.7,.1,.2});avg.add({.7,.1,.2});avg.add(final);
    auto result=avg.finish(final);
    assert(result[0]>result[1] && result[2]==0 && std::abs(result[0]+result[1]-1.)<1e-9);
}
