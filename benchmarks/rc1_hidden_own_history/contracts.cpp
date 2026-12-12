#include "belief.cpp"
#include "runtime.hpp"
#include "chance.hpp"

int main(){
    using namespace obscuro;
    auto near=[](double a,double b){if(std::abs(a-b)>1e-12)throw std::runtime_error("chance mismatch");};
    Vec one{.2,.8};
    hidden_history_chance(one,{7,7},7,true);
    near(one[0],.2); near(one[1],.8);
    Vec three{.4,.6,0.};
    auto reference=hidden_history_chance(three,{7,7,8},7,false);
    near(three[2],0.); near(reference.variation,1./16.);
    auto changed=hidden_history_chance(three,{7,7,8},7,true);
    near(three[0],.375); near(three[1],.5625); near(three[2],.0625);
    near(changed.hidden_after,.0625); near(changed.hidden_before,0.);
    Vec duplicates{1.,0.,0.,0.};
    hidden_history_chance(duplicates,{7,8,8,9},7,true);
    near(duplicates[1],1./48.); near(duplicates[2],1./48.); near(duplicates[3],1./24.);
    near(duplicates[0]+duplicates[1]+duplicates[2]+duplicates[3],1.);
}
