#include "risk.hpp"
#include <cassert>
int main(){
    assert(risk_estimate(.1,2,20,true)==.1);
    assert(risk_estimate(.8,2,20,true)==.1);
    assert(risk_estimate(.5,128,256,false)==.5);
    assert(risk_estimate(0.,0,256,false)<1e-12);
    assert(risk_estimate(.8,0,256,false)<.02);
    assert(risk_estimate(0.,256,256,false)>.98);
    assert(repriced(1.,.8)==-1.);
    assert(std::abs(repriced(.2,.5)-.2)<1e-12);
}
