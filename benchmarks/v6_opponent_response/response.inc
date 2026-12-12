// Input is a player's private pair of views, its own last destination and legal menu.
#include "response_weights.hpp"

inline Vec reply_probabilities(const std::string& view, const std::string& previous,
                              int last, bool side, const std::vector<Move>& menu) {
    State visible;
    visible.turn=side;
    for (int sq=0;sq<64;++sq) {
        char c=view.at(sq);
        if (c=='?' || c=='-') continue;
        const char* kind=std::strchr(symbols,char(std::tolower(c)));
        if (!kind) throw std::runtime_error("unknown private piece");
        visible.put(sq,int(kind-symbols),c>='A' && c<='Z');
    }
    U king_mask=visible.pieces[5]&visible.colors[side];
    if (!king_mask) throw std::runtime_error("private view lacks own king");
    int king=__builtin_ctzll(king_mask);
    constexpr double values[]={1,3,3,5,9,12};
    auto center=[](int sq){return std::abs(3.5-sq%8)+std::abs(3.5-sq/8);};
    Vec logits;
    for (Move move:menu) {
        int a=move.from,b=move.to,mover=visible.kind(a),victim=visible.kind(b);
        if (mover<0 || view[b]=='?') throw std::runtime_error("move outside private view");
        bool ep=mover==0 && a%8!=b%8 && victim<0;
        if (ep) victim=0;
        visible.ep=ep?b:-1;
        State child=::apply(visible,move);
        bool danger=attacked(child,b,!side), was=attacked(visible,a,!side);
        bool guard=attacked(child,b,side);
        int start_rank=side?a/8:7-a/8, end_rank=side?b/8:7-b/8;
        double v=values[mover]/9.;
        std::array<double,28> x{};
        x[mover]=1.;
        if (victim>=0) x[6+victim]=1.;
        x[12]=move.promotion>=0;
        x[13]=victim<0?0.:values[victim]/9.-v;
        x[14]=mover==5 && std::abs(b-a)==2;
        x[15]=(end_rank-start_rank)/7.;
        x[16]=(center(a)-center(b))/7.;
        x[17]=attacked(child,mover==5?b:king,!side);
        x[18]=danger; x[19]=was && !danger; x[20]=guard;
        x[21]=v*danger*!guard; x[22]=v*was*!danger;
        x[23]=std::max(std::abs(b%8-king%8),std::abs(b/8-king/8))/7.;
        x[24]=start_rank==0 && (mover==1 || mover==2);
        x[25]=victim>=0 && previous.at(b)!=view[b];
        x[26]=a==last; x[27]=b==last;
        logits.push_back(std::inner_product(x.begin(),x.end(),reply_weights,0.));
    }
    double best=*std::max_element(logits.begin(),logits.end());
    for (double& logit:logits) logit=std::exp(logit-best);
    return normalized(std::move(logits));
}

struct ResponseCounts { uint64_t confident=0, updates=0, moved=0, rejected=0; };

inline void observe_reply(PRM& rm, Vec& free_strategy, int predicted, const Vec& cf,
                          const Vec& means, double mass, ResponseCounts* counts) {
    if (predicted<0) { rm.observe(cf); return; }
    // The played strategy includes a fixed component. Optimize the residual
    // against its own baseline, then publish the mixture for the next traversal.
    if (!free_strategy.empty()) rm.strategy.swap(free_strategy);
    rm.observe(cf);
    free_strategy=rm.strategy;
    if (mass<=0 || means[predicted]+.15 < *std::max_element(means.begin(),means.end())) {
        if (counts) ++counts->rejected;
        return;
    }
    if (counts) {
        ++counts->updates;
        if (rm.strategy[predicted]<1.-1e-8) ++counts->moved;
    }
    for (double& p:rm.strategy) p*=2./3.;
    rm.strategy[predicted]+=1./3.;
}
