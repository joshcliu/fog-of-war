// Offline forks of a completed v7 search. The only action input is v7's published choice.
namespace reply_weight {
using namespace obscuro;

struct Coverage { double observed = 0., danger = 0.; };

inline Metrics measure(Search& search, Hist history, Move choice) {
    Metrics result;
    std::vector<Coverage> coverage(search.groups.size());
    int target = -1, placebo = -1;
    double highest = -1.;
    auto& actions = search.actual->actions;
    auto action = std::find_if(actions.begin(), actions.end(), [&](Move m){
        return m.from == choice.from && m.to == choice.to && m.promotion == choice.promotion;
    });
    if (action == actions.end()) throw std::runtime_error("published reply missing from menu");
    const auto index = static_cast<size_t>(action - actions.begin());
    for (size_t i = 0; i < search.groups.size(); ++i) {
        const auto& group = search.groups[i];
        auto& c = coverage[i];
        for (size_t j = 0; j < group.roots.size(); ++j) {
            const auto& node = *group.roots[j].node;
            if (node.histories[search.me] != history) continue;
            if (node.info != search.actual || node.children.size() != actions.size())
                throw std::runtime_error("incomplete or mismatched actual root");
            c.observed += group.chance[j];
            const auto& child = *node.children[index];
            if (child.terminal && child.value < 0.) c.danger += group.chance[j];
        }
        if (c.danger <= 0.) continue;
        const double fraction = c.danger / c.observed;
        if (fraction > highest || (fraction == highest && c.danger > coverage[target].danger)) {
            highest = fraction;
            target = static_cast<int>(i);
        }
    }
    if (target < 0) { result.text("excluded", "no represented losing continuation"); return result; }
    double smallest = infinity;
    for (size_t i = 0; i < coverage.size(); ++i) {
        if (coverage[i].observed <= 0. || coverage[i].danger > 0.) continue;
        const double gap = std::abs(coverage[target].observed - coverage[i].observed)
                         + std::abs(search.groups[target].prior - search.groups[i].prior);
        if (gap < smallest) { smallest = gap; placebo = static_cast<int>(i); }
    }
    if (placebo < 0) { result.text("excluded", "no comparison group"); return result; }
    const double delta = .03;
    const double donors = 1. - search.groups[target].prior - search.groups[placebo].prior;
    if (donors <= delta) { result.text("excluded", "insufficient common donor mass"); return result; }

    queen_weight::Snapshot snapshot(search);
    const auto expansions = search.expansions;
    auto evaluation_calls = [&](){
        uint64_t n = 0;
        for (const auto& evaluator : search.evaluators) n += evaluator->calls;
        return n;
    };
    const auto calls = evaluation_calls();
    for (const std::string arm : {"ordinary", "danger", "placebo", "repeat"}) {
        snapshot.restore();
        search.hard_deadline = infinity;
        if (arm == "danger" || arm == "placebo") {
            for (size_t i = 0; i < coverage.size(); ++i)
                if (int(i) != target && int(i) != placebo)
                    search.groups[i].prior *= (donors - delta) / donors;
            search.groups[arm == "danger" ? target : placebo].prior += delta;
        }
        double mass = 0., observed = 0., dangerous = 0.;
        for (size_t i = 0; i < coverage.size(); ++i) {
            const auto prior = search.groups[i].prior;
            mass += prior;
            observed += prior * coverage[i].observed;
            dangerous += prior * coverage[i].danger;
        }
        if (std::abs(mass - 1.) > 1e-8 || observed <= 0.)
            throw std::runtime_error("invalid fork mass");
        search.update_reaches();
        std::vector<bool> stable(actions.size(), true);
        for (int pass = 1; pass <= 512; ++pass) {
            search.iteration();
            if (pass >= 256) for (size_t j = 0; j < stable.size(); ++j)
                stable[j] = stable[j] && search.actual->rm.strategy[j] > 0.;
        }
        auto rng = search.rng;
        const Vec policy = purified(search.actual->rm.strategy, stable, search.pmax == 0.);
        const size_t selected = search.pmax == 0. ? draw(policy,rng) :
            static_cast<size_t>(std::max_element(policy.begin(),policy.end()) - policy.begin());
        Metrics branch, distribution;
        for (size_t j = 0; j < policy.size(); ++j) distribution.set(uci(actions[j]), policy[j]);
        branch.text("choice", uci(actions[selected]));
        branch.set("dangerShare", dangerous/observed);
        branch.set("passes", search.iterations - snapshot.iterations);
        branch.fields["strategy"] = distribution.json();
        result.fields[arm] = branch.json();
        if (evaluation_calls() != calls || search.expansions != expansions)
            throw std::runtime_error("tree changed in frozen fork");
    }
    if (result.fields.at("repeat") != result.fields.at("ordinary"))
        throw std::runtime_error("repeat failed");
    return result;
}
}
