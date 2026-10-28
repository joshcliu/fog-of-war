#include "policy.hpp"
#include <iostream>
#include <stdexcept>
using obscuro::belief_retry_budget;
void require(bool x){if(!x)throw std::runtime_error("retry-budget boundary failed");}
int main(){
    for(double hard:{-.1,0.,.0005,.01,.05,.1,1.,1.5,5.,180.})
        for(double turn:{0.,.02,.5,1.,1.499999,1.5,5.}){
            require(belief_retry_budget(false,hard,turn)==std::max(.001,std::min(.05,hard)));
            if(turn<1.5)require(belief_retry_budget(true,hard,turn)==belief_retry_budget(false,hard,turn));
        }
    require(belief_retry_budget(true,5.,1.5)==.5);
    require(belief_retry_budget(true,.2,1.5)==.2);
    for(double turn:{1.5,2.,3.,6.})require(turn-belief_retry_budget(true,turn,turn)>=1.);
    std::cout<<"Retry-budget boundary and disabled-parity checks passed\n";
}
