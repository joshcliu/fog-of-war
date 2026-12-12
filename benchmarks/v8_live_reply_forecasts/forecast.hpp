// Read a completed focal decision. Never inspect or query the live opponent.
namespace live_forecast {
using namespace obscuro;
using Distribution = std::map<std::string,double>;

inline std::string json(const Distribution& distribution) {
    Metrics result;
    for (const auto& [move,weight]:distribution) result.set(move,weight);
    return result.json();
}

struct Readout {
    Distribution policy, uniform, legalMass;
    double searched=0., direct=0.;
};

inline Readout read(Search& search,const WeightedRoots& roots,size_t index) {
    Readout out;
    for (const auto& [node,weight]:roots) {
        auto reply=node->children.at(index);
        if (reply->terminal) {
            out.policy["END"]+=weight;
            out.uniform["END"]+=weight;
            out.legalMass["END"]+=weight;
            continue;
        }
        const auto actions_ = actions(reply->board);
        if (actions_.empty()) throw std::runtime_error("empty nonterminal reply menu");
        auto info=reply->info;
        if (info) out.direct+=weight;
        else {
            auto it=search.infos.find({!search.me,reply->histories[!search.me]});
            if (it!=search.infos.end()) info=it->second;
        }
        if (info) {
            if (info->identity!=Identity{!search.me,reply->histories[!search.me]} ||
                info->actions.size()!=actions_.size()) throw std::runtime_error("wrong defender information set");
            out.searched+=weight;
        }
        for (size_t b=0;b<actions_.size();++b) {
            const auto name=uci(actions_[b]);
            if (info && uci(info->actions[b])!=name) throw std::runtime_error("wrong reply menu");
            const double uniform=1./actions_.size();
            out.legalMass[name]+=weight;
            out.uniform[name]+=weight*uniform;
            out.policy[name]+=weight*(info?info->rm.strategy.at(b):uniform);
        }
    }
    return out;
}

inline Metrics run(Agent& actor,const std::string& move,uint64_t seed) {
    auto& search=*actor.search;
    if (!search.actual || search.actual->identity!=Identity{search.me,actor.history})
        throw std::runtime_error("stale focal decision");
    auto& menu=search.actual->actions;
    size_t index=0;
    while (index<menu.size() && uci(menu[index])!=move) ++index;
    if (index==menu.size()) throw std::runtime_error("played move absent");
    WeightedRoots all;
    double total=0.;
    for (const auto& [node,weight]:search.weighted_roots(true)) {
        if (node->info!=search.actual || weight<=0.) continue;
        all.emplace_back(node,weight);
        total+=weight;
    }
    Metrics out;
    out.set("paths",all.size());
    if (all.empty()) return out;
    for (auto& entry:all) entry.second/=total;
    RNG rng(seed);
    auto panel=archived_reply::panel(search,rng);
    const auto whole=read(search,all,index);
    const auto sample=read(search,panel,index);
    out.fields["full"]=json(whole.policy);
    out.fields["native"]=json(sample.policy);
    out.fields["uniform"]=json(sample.uniform);
    out.fields["legalPanel"]=json(sample.legalMass);
    out.fields["legalFull"]=json(whole.legalMass);
    out.set("searchedMass",sample.searched);out.set("expandedMass",sample.direct);
    out.set("samplePaths",panel.size());
    // Same seed, frozen panel selector and two-action pricing as the archived experiment.
    // Calling it last keeps its evaluator cache writes out of both native readouts.
    out.fields["privateProbe"]=archived_reply::run(actor,move,seed).json();
    return out;
}
}
