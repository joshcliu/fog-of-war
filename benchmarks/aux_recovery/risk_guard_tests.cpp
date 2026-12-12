// Compile against the frozen candidate headers; never rebuild the playing bot.
#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>
using namespace obscuro;
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
int main(){
    Options defaults;
    require(defaults.risk_guard<0,"Guard is not disabled by default");
    require(guarded_choice(0,{.20,0.,.02},{1.,.3,.8},.05)==2,"Must select highest utility within risk band");
    require(guarded_choice(0,{.05,0.},{1.,0.},.05)==0,"Boundary should preserve selected move");
    require(guarded_choice(0,{.051,0.},{1.,0.},.05)==1,"Outside boundary should override");
    require(guarded_choice(1,{1.,1.},{1.,0.},.05)==1,"All-losing tie should preserve selected move");
    require(guarded_choice(1,{.3,.3},{1.,0.},.05)==1,"Risk tie should preserve mixed choice");
    std::vector<State> worlds{
        from_fen("k7/8/8/8/8/8/5K2/7r w - - 0 1"),
        from_fen("k6r/8/8/8/8/8/5K2/8 w - - 0 1")};
    auto losses=immediate_loss_fractions(worlds,{0,1},{parse_move("f2e1"),parse_move("f2e2")},true);
    require(losses==Vec{.5,0.},"Incorrect private-support king exposure");
    require(guarded_choice(0,losses,{1.,0.},.05)==1,"Should avoid exposed king");
    bool expired=false;
    try{immediate_loss_fractions(worlds,{0,1},{parse_move("f2e1")},true,now()-1.);}
    catch(const Deadline&){expired=true;}
    require(expired,"Expired audit must not return a partial risk vector");
    std::cout<<"Frozen guard boundaries, utility ranking, exposure and deadline checks passed\n";
}
