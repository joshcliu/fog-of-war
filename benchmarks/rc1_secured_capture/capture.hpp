// Called after a completed RC1 search. The gross material floor is relative
// to this hypothetical board, and every legal opposing reply is admitted.
#pragma once
namespace obscuro {
inline int capture_delta(const State& s,Move m) {
    constexpr int value[]={1,3,3,5,9,0};
    int victim=s.kind(m.to);
    int gain=victim<0 ? 0 : value[victim];
    if(victim<0 && m.to==s.ep && s.kind(m.from)==0 && m.from%8!=m.to%8) ++gain;
    if(m.promotion>=0) gain+=value[m.promotion]-1;
    return gain;
}
inline std::string secured_menu(const Pool& pool,RNG rng) {
    auto indices=sample_indices(pool.states.size(),std::min<size_t>(96,pool.states.size()),rng);
    if(indices.empty())throw std::runtime_error("No compatible boards");
    const auto menu=actions(pool.states[indices.front()]);
    std::ostringstream o;o<<"{";
    bool first=true;
    for(auto a:menu) {
        int gain=capture_delta(pool.states[indices.front()],a);
        if(gain<3)continue;
        int wins=0,secure=0,unsafe=0;
        for(size_t index:indices) {
            const State& b=pool.states[index];
            if(capture_delta(b,a)!=gain)throw std::runtime_error("Private capture gain disagreement");
            State after=::apply(b,a);
            auto terminal_value=terminal(after);
            auto win=[&](double v){return v*(b.turn?1.:-1.)>0;};
            if(terminal_value) {
                wins+=win(*terminal_value); secure+=win(*terminal_value);
                unsafe+=win(-*terminal_value);
                continue;
            }
            bool pass=true;
            moves(after,after.turn,[&](Move reply){
                if(!pass)return;
                auto end=terminal(::apply(after,reply));
                pass=end ? win(*end) : gain-capture_delta(after,reply)>=3;
            });
            secure+=pass;
        }
        if(!first)o<<",";first=false;
        o<<quote(uci(a))<<":["<<gain<<","<<secure<<","<<unsafe<<","<<wins<<"]";
    }
    o<<"}";return o.str();
}
}
