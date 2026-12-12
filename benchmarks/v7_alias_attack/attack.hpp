// Read only the mover's finished v7 tree. A comparison reuses one defender
// strategy on both branches only within the same hypothetical private history.
#pragma once
namespace alias_attack {
using namespace obscuro;

struct Evidence {
    double matching = 0., captureGain = 0., cachedLoss = 0., terminalLoss = 0.;
    double estimatedGain(double nativeCost) const {
        return captureGain - std::max({0., cachedLoss, nativeCost});
    }
};

inline WeightedRoots panel(Search& search, uint64_t seed) {
    WeightedRoots roots;
    for (const auto& group : search.groups)
        for (size_t i = 0; i < group.roots.size(); ++i) {
            const auto& node = group.roots[i].node;
            double weight = group.prior * group.chance[i];
            if (node->info == search.actual && weight > 0.) roots.emplace_back(node, weight);
        }
    double total = 0.;
    for (const auto& row : roots) total += row.second;
    if (total <= 0.) return {};
    for (auto& row : roots) row.second /= total;
    constexpr size_t limit = 24;
    if (roots.size() <= limit) return roots;
    RNG rng(seed);
    const double offset = std::generate_canonical<double,53>(rng);
    WeightedRoots subset;
    size_t j = 0;
    double end = roots.front().second;
    for (size_t i = 0; i < limit; ++i) {
        double mark = (i + offset)/limit;
        while (mark >= end && j + 1 < roots.size()) end += roots[++j].second;
        if (subset.empty() || subset.back().first != roots[j].first)
            subset.emplace_back(roots[j].first, 0.);
        subset.back().second += 1./limit;
    }
    return subset;
}

inline bool same_menu(const std::vector<Move>& a, const std::vector<Move>& b) {
    if (a.size()!=b.size()) return false;
    for (size_t i=0; i<a.size(); ++i)
        if (a[i].from!=b[i].from || a[i].to!=b[i].to || a[i].promotion!=b[i].promotion) return false;
    return true;
}

inline std::vector<bool> exposes_king(const State& state, const std::vector<Move>& replies) {
    std::vector<bool> result;
    for (const auto move : replies) result.push_back(!survived(::apply(state, move), state.turn));
    return result;
}

inline double gain(const std::vector<bool>& ordinary, const std::vector<bool>& alternative,
                   const Vec& policy, double ordinaryValue) {
    double difference = 0.;
    for (size_t i=0; i<policy.size(); ++i) {
        // An immediate win replaces the continuation, so
        // the remaining upside is larger on a losing board.
        difference += policy[i]*(int(alternative[i])-int(ordinary[i]));
    }
    return difference * (1.-std::clamp(ordinaryValue, -1., 1.));
}

inline Move select(Agent& actor, Move ordinary, uint64_t seed, double deadline, Metrics& log) {
    auto& search = *actor.search;
    auto info = search.actual;
    if (!info || info->identity != Identity{search.me,actor.history})
        throw std::runtime_error("alias attack: stale root");
    const auto& moves = info->actions;
    size_t base = 0;
    while (base < moves.size() && uci(moves[base]) != uci(ordinary)) ++base;
    if (base==moves.size()) throw std::runtime_error("alias attack: missing ordinary move");
    auto roots = panel(search, seed);
    log.text("aliasOrdinary",uci(ordinary));
    log.set("aliasRoots",roots.size());
    std::vector<Evidence> data(moves.size());
    double modeledMass = 0.;
    for (const auto& [root, weight] : roots) {
        auto ref = root->children.at(base);
        std::vector<Move> replies;
        Vec distribution;
        std::vector<bool> baseline;
        if (!ref->terminal) {
            replies = actions(ref->board);
            if (replies.empty()) throw std::runtime_error("alias attack: empty nonterminal menu");
            distribution.assign(replies.size(),1./replies.size());
            auto defender = search.infos.find({!search.me,ref->histories[!search.me]});
            if (defender != search.infos.end() && same_menu(defender->second->actions,replies)) {
                const auto& p = defender->second->rm.strategy;
                for (size_t b=0; b<replies.size(); ++b) distribution[b] = .5*(distribution[b]+p.at(b));
                modeledMass += weight;
            }
            baseline = exposes_king(ref->board, replies);
        }
        for (size_t a=0; a<moves.size(); ++a) {
            if (now() >= deadline) { log.flag("aliasExpired",true); return ordinary; }
            if (a==base) continue;
            const auto alt = root->children.at(a);
            auto& d = data[a];
            d.cachedLoss += weight*(ref->value-alt->value);
            if ((alt->terminal && alt->value<0. && !(ref->terminal && ref->value<0.))
                || (ref->terminal && ref->value>0. && !(alt->terminal && alt->value>0.))) d.terminalLoss += weight;
            if (ref->terminal || alt->terminal || ref->histories[!search.me] != alt->histories[!search.me]) continue;
            if (!same_menu(actions(alt->board),replies)) continue;
            d.matching += weight;
            d.captureGain += weight*gain(baseline,exposes_king(alt->board,replies),distribution,ref->value);
        }
    }
    size_t best=base;
    unsigned matches=0, opportunities=0;
    double bestRaw=0.;
    double bestGain=0.;
    for (size_t i=0; i<moves.size(); ++i) {
        auto& d=data[i];
        matches += d.matching>0.;
        opportunities += d.captureGain>0.;
        bestRaw=std::max(bestRaw,d.captureGain);
        double improvement=d.estimatedGain(info->utilities[base]-info->utilities[i]);
        if (d.terminalLoss==0. && d.captureGain>0. && improvement>bestGain) {best=i; bestGain=improvement;}
    }
    log.set("aliasMatchedAlternatives",matches);
    log.set("aliasPositiveTactics",opportunities);
    log.set("aliasBestRawGain",bestRaw);
    log.flag("aliasComplete",true);
    log.set("aliasModeledMass",modeledMass);
    log.set("aliasMatchingMass",data[best].matching);
    log.set("aliasTacticalGain",data[best].captureGain);
    log.set("aliasGainNetOfCost",bestGain);
    log.flag("aliasSwitch",best!=base);
    return moves[best];
}
}
