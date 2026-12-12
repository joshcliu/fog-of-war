// Both schedules traverse the retained pre-reply tree. Only the private-view filter changes.
namespace reveal_timing {
using namespace obscuro;
constexpr size_t request = 128;
constexpr size_t updates = 64;

struct Replies {
    std::string first;
    std::vector<size_t> indices;
};

inline Vec exploratory_policy(const Vec& policy) {
    Vec weights = policy;
    for (auto& w : weights) w = .9*w + .1/weights.size();
    return weights;
}

inline Metrics probe(Agent& agent, uint64_t seed, const std::string& committed,
                     const std::string& first, const std::string& second) {
    const bool blind = first=="-" && second=="-";
    if (!blind && (first.size()!=64 || second.size()!=64))
        throw std::runtime_error("expected two private observations");
    auto& s = *agent.search;
    if (!s.actual || s.actual->identity!=Identity{s.me,agent.history})
        throw std::runtime_error("no current private root");
    solver_order::DeadlineScope no_cutoff(s);
    size_t move_index=0;
    while (move_index<s.actual->actions.size() && uci(s.actual->actions[move_index])!=committed) ++move_index;
    if (move_index==s.actual->actions.size()) throw std::runtime_error("unknown committed move");
    RNG random(seed);
    std::vector<NodePtr> parents;
    Vec cumulative;
    double mass=0.;
    for (const auto& group : s.groups) for (size_t i=0; i<group.roots.size(); ++i) {
        const auto& root=group.roots[i].node;
        const auto weight=group.reach*group.chance[i];
        if (root->histories[s.me]!=agent.history || weight<=0.) continue;
        if (root->info!=s.actual) throw std::runtime_error("wrong action menu");
        const auto& parent=root->children.at(move_index);
        if (parent->terminal || (!blind && observation(parent->board,s.me)!=first)) continue;
        parents.push_back(parent);
        cumulative.push_back(mass+=weight);
    }

    std::unordered_map<const Node*, Replies> cache;
    std::map<std::string,size_t> used;
    size_t menus=0, children=0, prerequisites=0, attempts=0, deepest=0;
    auto expand=[&](const NodePtr& node) {
        if (!s.expand(node,*s.evaluators.front())) return false;
        ++menus;
        children+=node->children.size();
        return true;
    };
    const auto evaluations=agent.evaluators.front()->calls;
    for (; !parents.empty() && menus<request && attempts<8192; ++attempts) {
        if (attempts%32==0 && s.memory_pressure()) break;
        auto draw_mass=std::generate_canonical<double,53>(random)*mass;
        size_t i=std::upper_bound(cumulative.begin(),cumulative.end(),draw_mass)-cumulative.begin();
        auto parent=parents[std::min(i,parents.size()-1)];
        auto [it,inserted]=cache.try_emplace(parent.get());
        auto& options=it->second;
        if (inserted) {
            options.first=observation(parent->board,s.me);
            auto moves=actions(parent->board);
            for (size_t j=0; j<moves.size(); ++j) {
                if (blind || observation(::apply(parent->board,moves[j]),s.me)==second)
                    options.indices.push_back(j);
            }
        }
        if (options.indices.empty()) continue;
        if (parent->children.empty() && expand(parent)) ++prerequisites;
        if (parent->children.empty() || menus==request) continue;
        Vec allowed;
        const auto weights=exploratory_policy(parent->info->rm.strategy);
        for (size_t j:options.indices) allowed.push_back(weights.at(j));
        size_t action=options.indices.at(draw(normalized(std::move(allowed)),random));
        auto node=parent->children.at(action);
        const auto key=options.first+observation(node->board,s.me);
        if (!blind && key!=first+second) throw std::runtime_error("mismatched private path");
        for (size_t depth=0; depth<=8 && !node->terminal; ++depth) {
            if (node->children.empty()) {
                if (expand(node)) { ++used[key]; deepest=std::max(deepest,depth); }
                break;
            }
            node=node->children.at(draw(exploratory_policy(node->info->rm.strategy),random));
        }
    }
    const auto start_iterations=s.iterations;
    solver_work::cfr=solver_work::values=0;
    if (menus==request) {
        solver_work::enabled=true;
        for (size_t i=0; i<updates; ++i) s.iteration();
        solver_work::enabled=false;
        if (s.iterations-start_iterations!=updates) throw std::runtime_error("partial solve");
    }
    std::ostringstream entries;
    entries<<"{";
    bool comma=false;
    for (const auto& [key,count]:used) {
        if (comma) entries<<",";
        entries<<quote(key)<<":"<<count;
        comma=true;
    }
    entries<<"}";
    Metrics m;
    m.fields["privateMenus"]=entries.str();
    m.set("menus",menus); m.set("children",children); m.set("prerequisites",prerequisites);
    m.set("completedUpdates",s.iterations-start_iterations); m.set("evaluatorCalls",agent.evaluators.front()->calls-evaluations);
    m.set("cfrNodeVisits",solver_work::cfr); m.set("valueNodeVisits",solver_work::values);
    m.set("rootsWithFirstView",parents.size()); m.set("attempts",attempts); m.set("deepest",deepest);
    m.flag("blind",blind); m.text("committed",committed);
    return m;
}
}

