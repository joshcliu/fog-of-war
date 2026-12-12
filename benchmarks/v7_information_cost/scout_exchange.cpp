#include "belief.cpp"

namespace {
constexpr int values[] = {1, 3, 3, 5, 9, 0};
int captured(const State& state, Move m) {
    const int target = state.kind(m.to);
    int gain = target >= 0 ? values[target] : 0;
    if (target < 0 && state.kind(m.from)==0 && m.to==state.ep && m.from%8!=m.to%8) gain = 1;
    if (m.promotion >= 0) gain += values[m.promotion] - 1;
    return gain;
}

struct Exposure { bool any=false, moved=false, hidden=false; };
Exposure measure(const State& before, Move action) {
    const int already=captured(before,action);
    const State after=::apply(before,action);
    const bool us=before.turn;
    Exposure result;
    if (!survived(after,us) || after.halfmove>=100) return result;
    const U our_view=visible(before,us);
    moves(after,!us,[&](Move take){
        const int victim=after.kind(take.to);
        if (victim<0 || victim==5 || !(after.colors[us]&bit(take.to))) return;
        const int gain=captured(after,take)-already;
        if (gain<3) return;
        const State taken=::apply(after,take);
        if (!survived(taken,!us) || taken.halfmove>=100) return;
        int reply_gain=0;
        moves(taken,us,[&](Move reply){
            if (reply.to!=take.to) return;
            if (survived(::apply(taken,reply),us))
                reply_gain=std::max(reply_gain,captured(taken,reply));
        });
        if (gain-reply_gain>=3) {
            result.any=true;
            result.moved|=take.to==action.to;
            result.hidden|=!(our_view&bit(take.from));
        }
    });
    return result;
}
}

extern "C" int compare_exchanges(void* handle,const char* old_action,const char* new_action,uint64_t* n) {
    const auto& states=static_cast<Pool*>(handle)->states;
    for(const auto& s:states) {
        Move pair[2]; bool found[2]={false,false};
        moves(s,s.turn,[&](Move m){
            const auto token=uci(m);
            if(token==old_action){pair[0]=m;found[0]=true;}
            if(token==new_action){pair[1]=m;found[1]=true;}
        });
        if(!found[0] || !found[1]) return 1;
        const auto a=measure(s,pair[0]), b=measure(s,pair[1]);
        ++n[0]; n[1]+=a.any;n[2]+=b.any;n[3]+=!a.any&&b.any;n[4]+=a.any&&!b.any;
        n[5]+=a.moved;n[6]+=b.moved;n[7]+=a.hidden;n[8]+=b.hidden;
    }
    return 0;
}
