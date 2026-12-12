#include "belief.cpp"
#include "runtime.hpp"
#include "sampling.hpp"
#include "probe.hpp"

int main(){
    initialize();
    Pool pool(false,4000000);
    auto start=pool.states.at(0);
    pool.states.clear();
    const auto menu=obscuro::actions(start);
    std::string view;
    for(auto move:menu){
        auto child=::apply(start,move);
        auto observation_now=observation(child,false);
        if(view.empty())view=observation_now;
        if(observation_now==view)pool.states.push_back(child);
    }
    if(pool.states.size()<8)throw std::runtime_error("fixture lacks distinct private worlds");
    obscuro::RNG rng(1298),control=rng;
    std::unordered_set<State,Hash> two{pool.states[0],pool.states[1]};
    auto measure=[&](size_t width){
        return obscuro::distinct_forecast(pool,two,{{2,1.}},7,width,rng);
    };
    auto a=measure(8),b=measure(2);
    if(a.fields.at("oldBoards")!="3" || a.fields.at("extendedBoards")!="8" ||
       b.fields.at("oldBoards")!="3" || b.fields.at("extendedBoards")!="3" || rng()!=control())
        throw std::runtime_error("nested draw or archived RNG mutated");

    Pool hidden(true,4000000);
    hidden.states={from_fen("k7/7r/8/8/8/8/8/4K3 w - - 0 1"),
                   from_fen("k7/5r2/8/8/8/8/8/4K3 w - - 0 1")};
    if(observation(hidden.states[0],true)!=observation(hidden.states[1],true))
        throw std::runtime_error("slider fixture reveals the rook");
    auto risk=obscuro::distinct_forecast(hidden,{hidden.states[0]},{},5,2,rng);
    auto expected=std::string("\"e1f2\":")+obscuro::array_json({.5,0.,.5});
    if(risk.fields.at("risks").find(expected)==std::string::npos)
        throw std::runtime_error("missed hidden rook or mixed the three samples");
}
