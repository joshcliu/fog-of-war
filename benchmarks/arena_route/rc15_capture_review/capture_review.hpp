#pragma once
// Included after decision_layer.hpp in the packaged worker.
namespace capture_review {
constexpr int material[] = {1,3,3,5,9,0};
constexpr size_t sample_limit = 2048;

inline bool ordinary_capture(const State& s, Move move) {
    const int piece = s.kind(move.from), victim = s.kind(move.to);
    return piece >= 1 && piece < 5 && victim >= 0 && victim < 5 &&
           (s.colors[!s.turn] & bit(move.to)) && material[piece] > material[victim] && move.promotion < 0;
}

// Compute the loss that survives the best immediate same-square retake. Either
// side may decline the exchange. Hidden refers to the observation before our move.
inline double loss(const State& board, Move move, U seen) {
    const bool us = board.turn;
    const int piece = board.kind(move.from), victim = board.kind(move.to);
    if (piece <= 0 || piece == 5 || victim == 5 || move.promotion >= 0) return 0.;
    const int credit = victim < 0 ? 0 : material[victim];
    if (credit >= material[piece]) return 0.;
    const State next = ::apply(board,move);
    if (!survived(next,us)) return 0.;
    U sources = obscuro::layer_king_attackers(next,move.to,!us) & ~seen;
    double worst = 0.;
    while (sources) {
        const int from = pop(sources), taker = next.kind(from);
        const bool promotes = taker==0 && move.to/8==(us ? 0 : 7);
        // A promoting pawn may choose any piece. Evaluate each legal promotion.
        for (int promotion=promotes?1:-1; promotion<=(promotes?4:-1); ++promotion) {
            const State reply = ::apply(next,Move{from,move.to,promotion});
            if (!survived(reply,!us)) continue;
            const int taken = promotes ? promotion : taker;
            const int promotion_gain = promotes ? material[taken]-1 : 0;
            int recovery = 0;
            U defenders = obscuro::layer_king_attackers(reply,move.to,us);
            while (defenders) {
                const int source = pop(defenders);
                const bool our_promo = reply.kind(source)==0 && move.to/8==(us?7:0);
                const State retake = ::apply(reply,Move{source,move.to,our_promo?4:-1});
                if (survived(retake,us))
                    recovery = std::max(recovery,material[taken]+(our_promo?8:0));
            }
            worst = std::max(worst,double(material[piece]-credit+promotion_gain-recovery));
        }
    }
    return worst;
}

struct Review {
    size_t pick = 0;
    size_t draws = 0;
    bool complete = false;
    double searched = 0., wider = 0.;
};

inline Review compare(const Pool& belief, const std::vector<std::pair<State,double>>& roots,
                      const std::vector<Move>& moves, const obscuro::Vec& values,
                      const obscuro::Vec& king_risk, size_t chosen, U seen,
                      uint64_t seed, double stop) {
    Review out;
    out.pick = chosen;
    const size_t n = belief.states.size();
    if (!n || roots.empty() || chosen>=moves.size() || values.size()!=moves.size() ||
        king_risk.size()!=moves.size() || !ordinary_capture(belief.states.front(),moves[chosen])) return out;
    std::vector<size_t> order(moves.size());
    std::iota(order.begin(),order.end(),0);
    std::stable_sort(order.begin(),order.end(),[&](size_t a,size_t b){return values[a]>values[b];});
    std::vector<size_t> picks{chosen};
    for (size_t a : order) {
        if (picks.size()==3 || values[a]+.12<values[chosen]) break;
        if (a!=chosen && king_risk[a]<=king_risk[chosen]+1e-12) picks.push_back(a);
    }
    if (picks.size()==1) return out;
    std::array<double,3> original{}, wider{};
    auto add = [&](const State& state,double weight,std::array<double,3>& sums) {
        for (size_t j=0;j<picks.size();++j) sums[j]+=weight*loss(state,moves[picks[j]],seen);
    };
    double root_sum=0.;
    for (const auto& entry : roots) {
        if (obscuro::now()>=stop) return out;
        add(entry.first,entry.second,original);
        root_sum+=entry.second;
    }
    if (!(root_sum>0.)) return out;
    const bool weighted=belief.weights.size()==n;
    const size_t count=std::min(n,sample_limit);
    auto weight=[&](size_t i){return weighted?double(belief.weights[i]):1.;};
    double total=0.;
    if (n<=sample_limit) {
        for(size_t i=0;i<n;i++) {
            if (obscuro::now()>=stop) return out;
            add(belief.states[i],weight(i),wider); total+=weight(i);
        }
    } else {
        double mass=0.;
        for(size_t i=0;i<n;i++) {
            if ((i%256==0) && obscuro::now()>=stop) return out;
            mass+=weight(i);
        }
        if (!(mass>0.)) return out;
        std::mt19937_64 rng(seed);
        const double offset=std::generate_canonical<double,53>(rng);
        size_t i=0;
        double cumulative=weight(0);
        for(size_t k=0;k<count;k++) {
            if (obscuro::now()>=stop) return out;
            const double target=(k+offset)*mass/count;
            while (i+1<n && cumulative<=target) {
                ++i; cumulative+=weight(i);
                if ((i%256==0) && obscuro::now()>=stop) return out;
            }
            add(belief.states[i],1.,wider);
        }
        total=count;
    }
    if (!(total>0.) || obscuro::now()>=stop) return out;
    out.complete=true; out.draws=count;
    out.searched=original[0]/root_sum; out.wider=wider[0]/total;
    if (out.wider-out.searched<.10) return out;
    auto score=[&](size_t j){
        return values[picks[j]]-.08*std::max(0.,wider[j]/total-original[j]/root_sum);
    };
    size_t best=0;
    for(size_t j=1;j<picks.size();j++) if(score(j)>score(best)) best=j;
    if (score(best)>score(0)+.01) out.pick=picks[best];
    return out;
}
} // namespace capture_review
