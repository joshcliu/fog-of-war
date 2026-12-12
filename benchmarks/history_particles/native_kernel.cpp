// Isolated batch interface. No belief truncation, sampling, RNG or policy here.
#include "../../native/belief.cpp"

struct HpnFacts {
    char fen[256], white[65], black[65], placement[96];
    uint64_t rights;
    int ep, turn, terminal;
};
struct HpnChild {
    char action[6];
    HpnFacts child, follow;
    int has_follow;
};

State hpn_apply(const State& s,Move m) {
    State next=::apply(s,m);
    // Referee FEN/key serialization cleans rights even in terminal children
    // where a king has just been captured. Keep that boundary canonical.
    for(bool side:{false,true}) {
        const int home=side?0:56;
        U allowed=(bit(home)|bit(home+7))&next.pieces[3]&next.colors[side]&~next.promoted;
        if(!(next.pieces[5]&next.colors[side]&bit(home+4)) || (next.promoted&bit(home+4)))allowed=0;
        next.rights&=~(U(255)<<home)|allowed;
    }
    return next;
}

std::vector<Move> hpn_legal(const State& s) {
    std::vector<Move> out; moves(s,s.turn,[&](Move m){out.push_back(m);});
    std::sort(out.begin(),out.end(),[](Move a,Move b){return uci(a)<uci(b);});
    return out;
}

HpnFacts hpn_facts(const State& s,const std::vector<Move>& legal) {
    HpnFacts f{};const auto fen=to_fen(s);
    copy_string(fen,f.fen,sizeof f.fen);
    copy_string(observation(s,true),f.white,sizeof f.white);
    copy_string(observation(s,false),f.black,sizeof f.black);
    auto placement=fen.substr(0,fen.find(' '));
    placement.erase(std::remove(placement.begin(),placement.end(),'~'),placement.end());
    copy_string(placement,f.placement,sizeof f.placement);
    f.rights=s.rights;f.turn=s.turn;f.ep=-1;
    for(auto m:legal) if(s.kind(m.from)==0 && m.to==s.ep &&
            !(s.occupied()&bit(m.to)) && m.from%8!=m.to%8) f.ep=s.ep;
    U previous_king=s.pieces[5]&s.colors[!s.turn];
    f.terminal=!previous_king || attacked(s,__builtin_ctzll(previous_king),s.turn) ||
        s.halfmove>=100 || legal.empty();
    return f;
}

extern "C" int hpn_expand(const char* fen,const char* recorded_own,
        HpnFacts* parent,HpnChild* children,size_t capacity,char* error,size_t error_size) {
    try {
        initialize();State s=from_fen(fen);auto legal=hpn_legal(s);
        if(legal.size()>capacity)throw std::runtime_error("Native history child capacity exceeded");
        *parent=hpn_facts(s,legal);
        for(size_t i=0;i<legal.size();++i) {
            auto& out=children[i];out={};copy_string(uci(legal[i]),out.action,sizeof out.action);
            State child=hpn_apply(s,legal[i]);auto next=hpn_legal(child);
            out.child=hpn_facts(child,next);
            if(recorded_own && *recorded_own && !out.child.terminal) {
                auto it=std::find_if(next.begin(),next.end(),[&](Move m){return uci(m)==recorded_own;});
                if(it!=next.end()) {
                    State follow=hpn_apply(child,*it);out.follow=hpn_facts(follow,hpn_legal(follow));
                    out.has_follow=1;
                }
            }
        }
        return int(legal.size());
    } catch(const std::exception& e) {
        if(error_size) {std::strncpy(error,e.what(),error_size-1);error[error_size-1]=0;}
        return -1;
    }
}

extern "C" size_t hpn_facts_size() {return sizeof(HpnFacts);}
extern "C" size_t hpn_child_size() {return sizeof(HpnChild);}
