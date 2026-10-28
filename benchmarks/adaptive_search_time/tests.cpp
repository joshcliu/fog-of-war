#define FOW_ANYTIME_TESTS
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
void arithmetic(){
    require(std::abs(adaptive_turn_allowance(180,2)-5)<1e-12,"Wrong initial allowance");
    require(std::abs(adaptive_turn_allowance(120,2)-4)<1e-12,"Wrong middle allowance");
    require(std::abs(adaptive_turn_allowance(60,2)-3)<1e-12,"Wrong low allowance");
    double previous=0.;
    for(double remaining:{0.,.001,.01,.1,.2,1.,2.,10.,30.,60.,120.,180.}){
        double b=adaptive_turn_allowance(remaining,2);
        require(b>=previous&&b<=remaining,"Clock allowance is not monotone or exceeds remaining bank");
        previous=b;
        for(double increment:{0.,.05,2.}){
            b=adaptive_turn_allowance(remaining,increment);
            require(b<=increment+remaining/60.+1e-10,"Incorrect increment handling");
        }
    }
    for(double left:{-1.,0.,.001,.01,.1,.5,1.,2.,5.}){
        auto w=adaptive_search_window(10.,10.+left);
        require(w.loop_seconds>=0&&w.finish_reserve>=0,"Negative search allocation");
        require(1.1*w.loop_seconds+w.finish_reserve<=std::max(0.,left)+1e-12,"Settle time not reserved");
    }
    require(adaptive_search_window(0,5).loop_seconds>4,"Loop cannot adapt upward");
    require(adaptive_search_window(4.8,5).loop_seconds<.2,"Late construction did not shrink loop");
    bool rejected=false;try{adaptive_search_window(0,infinity);}catch(const std::runtime_error&){rejected=true;}
    require(rejected,"Infinite dynamic deadline allowed");
}
void interruption(){
    // Exercise the same partial-CFR failure under the new clock controller.
    Options o;o.adaptive=true;o.anytime_search=true;o.adaptive_search_time=true;
    o.parallel=false;o.worlds=8;
    Agent a(true,o,true);a.observe(observation(a.belief.states[0],true));
    a.search->test_abort_iteration=1;auto move=a.choose(180);(void)move;
    require(a.last_metrics.fields.at("fallback")=="false","Dynamic time lost completed policy");
    require(a.search->policy_checkpoint.iterations==1&&!a.search->reuse_valid,"Partial policy or unsafe tree returned");
    require(std::stod(a.last_metrics.fields.at("turnBudget"))==5.,"Controller did not use new allowance");
    require(std::stod(a.last_metrics.fields.at("adaptiveLoopSeconds"))>1.,"Actual search target did not grow");
}
int main(){try{initialize();arithmetic();interruption();std::cout<<"Adaptive allowance, post-construction window, settle reserve and interruption passed\n";}
catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
