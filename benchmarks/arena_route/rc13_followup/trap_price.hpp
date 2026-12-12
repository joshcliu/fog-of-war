#pragma once
#include "reply_hazard.hpp"
#include "quiet_fit.hpp"

// The new piece at 'to' must itself cover a neighboring king step. This
// inexpensive filter avoids scoring all defender replies on ordinary leaves.
inline bool unseen_cover(const State& s, Move move) {
    bool defender=s.turn;
    U king=s.pieces[5]&s.colors[defender];
    if (!king) return false;
    int k=__builtin_ctzll(king);
    U targets=kings[k]&~s.colors[defender]&~(s.pieces[5]&s.colors[!defender]);
    int p=s.kind(move.to);
    if (p<0) return false;
    U reach=p==0?pawns[!defender][move.to]:p==1?knights[move.to]:p==5?kings[move.to]:
             slides(move.to,s.occupied(),p!=3,p!=2);
    return (reach&targets) && !attacked(s,k,!defender) && !(visible(s,defender)&bit(move.to));
}

inline double quiet_king_loss(const State& before,const State& child,const ReplyHazard& r) {
    bool side=child.turn;
    int men=__builtin_popcountll(child.colors[side]);
    U their=child.colors[!side];
    auto logit=[](double p) {
        p=std::clamp(p,1e-9,1.-1e-9);
        return std::clamp(std::log(p/(1.-p)),-8.,8.);
    };
    double inputs[]={logit(double(r.bad)/r.legal),logit(r.model),
        double(__builtin_popcountll(before.colors[side])>men),0.,
        double(__builtin_popcountll(visible(child,side)&their))/std::max(1,__builtin_popcountll(their)),
        double(men-1)};
    double z=quiet_intercept;
    for(size_t i=0;i<6;++i) z+=quiet_slope[i]*inputs[i];
    return 1./(1.+std::exp(-std::clamp(z,-50.,50.)));
}
