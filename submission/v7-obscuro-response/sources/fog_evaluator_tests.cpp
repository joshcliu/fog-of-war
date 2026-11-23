#include "belief.cpp"
#include "runtime.hpp"
#include <cassert>
#include <cstdio>

using namespace obscuro;
State flipped(const State& s) {
    State r;r.turn=!s.turn;r.halfmove=s.halfmove;r.fullmove=s.fullmove;
    if(s.ep>=0)r.ep=s.ep^56;
    for(int square=0;square<64;square++) {
        if(s.kind(square)>=0)r.put(square^56,s.kind(square),!(s.colors[true]&bit(square)),s.promoted&bit(square));
        if(s.rights&bit(square))r.rights|=bit(square^56);
    }
    return r;
}
int main(int argc,char**) {
    initialize();
    std::vector<State> states{
        from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"),
        from_fen("4k3/1r6/8/3pP3/8/5N2/8/R3K2R w KQ d6 0 24"),
        from_fen("6k1/5ppp/8/7Q/8/8/4PPP1/6KR b - - 0 31")
    };
    FogValueModel model;model.blend=.15;
    for(size_t i=0;i<fog_feature_count;i++)model.weights[i]=(int(i)%3-1)*.23;
    for(const auto& s:states)for(double sf:{-.99,-.3,0.,.7,.99}) {
        auto a=fog_features(s,sf),b=fog_features(flipped(s),-sf);
        for(size_t i=0;i<a.size();i++){assert(std::isfinite(a[i]));assert(std::abs(a[i]+b[i])<1e-12);}
        double v=model.predict(s,sf);assert(v>=-1.&&v<=1.);
        assert(std::abs(v+model.predict(flipped(s),-sf))<1e-12);
        model.blend=0.;assert(model.predict(s,sf)==sf);model.blend=.15;
    }
    std::string path="/tmp/fog-value-model-test-"+std::to_string(getpid());
    {
        std::ofstream out(path);out<<"fog-value-v1 "<<fog_feature_count<<'\n';
        for(size_t i=0;i<fog_feature_count;i++)out<<fog_feature_names[i]<<" "<<model.weights[i]<<'\n';
    }
    auto loaded=FogValueModel::load(path,.15);
    assert(loaded.weights==model.weights);
    Evaluator evaluator("",true);evaluator.load_fog_model(path,.15);
    bool threw=false;try{FogValueModel::load(path,.3);}catch(const std::runtime_error&){threw=true;}assert(threw);
    {std::ofstream out(path);out<<"fog-value-v0 14\n";}
    threw=false;try{FogValueModel::load(path);}catch(const std::runtime_error&){threw=true;}assert(threw);
    std::remove(path.c_str());
    // The production evaluator's terminal branch must retain exact utilities.
    State before=from_fen("7k/8/8/8/8/8/8/K6r w - - 0 1");
    Move move=parse_move("a1b1");State after=::apply(before,move);
    auto value=evaluator.children(before,{move},{after});assert(value[0]==-1.);
    if(argc>1) {
        volatile double result=0.;double start=now();constexpr int trials=100000;
        for(int i=0;i<trials;i++)result+=model.predict(states[i%states.size()],double(i%100)/100.);
        std::cout<<"feature_and_prediction_microseconds "<<(now()-start)*1e6/trials<<" checksum "<<result<<'\n';
    }
    std::cout<<"fog evaluator tests passed\n";
}
