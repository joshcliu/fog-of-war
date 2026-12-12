// One experimental second on the acting player's live private tree.
namespace alternating_opening {
using namespace obscuro;

inline size_t best(const Vec& policy) {
    return std::max_element(policy.begin(), policy.end()) - policy.begin();
}

inline bool policy_moved(const Vec& before, const Vec& after) {
    if (best(before) != best(after)) return true;
    double distance = 0.;
    for (size_t i = 0; i < before.size(); ++i) distance += std::abs(after[i] - before[i]);
    return distance >= .10; // Five percentage points of probability redistributed.
}

struct Frontier {
    Search& search;
    RNG& rng;
    std::vector<NodePtr> roots;
    Vec cumulative, action_weights;
    size_t attempts = 0, shallow = 0, followups = 0;

    void index(const Agent& agent, double deadline) {
        action_weights = search.actual->rm.strategy;
        for (double& weight : action_weights) weight = .8 * weight + .2 / action_weights.size();
        double total = 0.;
        for (const auto& group : search.groups) {
            for (size_t i = 0; i < group.roots.size(); ++i) {
                check_time(deadline);
                const auto& node = group.roots[i].node;
                const double weight = group.reach * group.chance[i];
                if (node->histories[search.me] != agent.history || weight <= 0.) continue;
                if (node->info != search.actual || node->children.size() != action_weights.size())
                    throw std::runtime_error("inconsistent alternating root");
                roots.push_back(node);
                total += weight;
                cumulative.push_back(total);
            }
        }
    }

    void expand(bool allow_followups) {
        ++attempts;
        double sample = std::generate_canonical<double, 53>(rng) * cumulative.back();
        size_t index = std::upper_bound(cumulative.begin(), cumulative.end(), sample) - cumulative.begin();
        auto reply = roots[std::min(index, roots.size()-1)]->children[draw(action_weights, rng)];
        if (reply->terminal) return;
        auto& evaluator = *search.evaluators.front();
        if (reply->children.empty() && search.expand(reply, evaluator)) ++shallow;
        if (!allow_followups || reply->children.empty()) return;
        Vec weights = reply->info->rm.strategy;
        for (size_t i = 0; i < weights.size(); ++i) {
            const auto& next = reply->children[i];
            if (next->terminal || !next->children.empty()) {
                weights[i] = 0.;
                continue;
            }
            auto view = search.infos.find({search.me, next->histories[search.me]});
            double uncertainty = 1.;
            if (view != search.infos.end()) {
                const auto& policy = view->second->rm.strategy;
                uncertainty -= policy[best(policy)];
            }
            weights[i] = (.9 * weights[i] + .1 / weights.size()) * (1. + uncertainty);
        }
        if (std::accumulate(weights.begin(), weights.end(), 0.) == 0.) return;
        auto next = reply->children[draw(normalized(std::move(weights)), rng)];
        if (search.expand(next, evaluator)) ++followups;
    }
};

inline Metrics probe(Agent& agent, const std::string& native, uint64_t seed) {
    double start = now(), end = start + 1.;
    Search& search = *agent.search;
    auto info = search.actual;
    if (!info || info->identity != Identity{search.me, agent.history})
        throw std::runtime_error("stale private opening search");
    struct Restore { double& field; double old; ~Restore() { field = old; } };
    Restore restore{search.hard_deadline, search.hard_deadline};
    RNG rng(seed), commit_rng(seed + 1);
    Frontier frontier{search, rng};
    const double commit_draw = std::generate_canonical<double, 53>(commit_rng);
    std::vector<bool> stable(info->actions.size(), true);
    std::string selected = native, stop = "reserve";
    size_t updates = 0, bursts = 0, compared = 0, moving = 0, quiet = 0, depth_integrated = 0;
    double longest_pass = 0., expansion_seconds = 0., solver_seconds = 0.;

    auto integrate = [&](double until) {
        // The burst boundary is soft. Never interrupt a solver pass just to start another batch.
        search.hard_deadline = end;
        while (now() < until) {
            double before = now();
            search.iteration();
            longest_pass = std::max(longest_pass, now() - before);
            ++updates;
            depth_integrated = frontier.followups;
            const auto& strategy = info->rm.strategy;
            for (size_t i = 0; i < stable.size(); ++i) stable[i] = stable[i] && strategy[i] > 0.;
            auto policy = purified(strategy, stable, search.pmax == 0.);
            size_t choice = best(policy);
            if (search.pmax == 0.) {
                double c = 0.;
                for (size_t i = 0; i < policy.size(); ++i) {
                    c += policy[i];
                    if (commit_draw < c || i + 1 == policy.size()) { choice = i; break; }
                }
            }
            selected = uci(info->actions.at(choice));
        }
    };

    try {
        frontier.index(agent, start + .70);
    } catch (const Deadline&) {
        // Sampling a truncated root index would introduce an order-dependent prior.
        frontier.roots.clear();
        stop = "index-deadline";
    }
    while (!frontier.roots.empty()) {
        double available = end - std::max(.30, 2. * longest_pass);
        double begin = now();
        if (available <= begin) break;
        if (search.memory_pressure()) { stop = "memory"; break; }
        const auto prior = info->rm.strategy;
        const size_t original = frontier.shallow + frontier.followups;
        const size_t before_updates = updates;
        const double burst_end = std::min(begin + .060, available);
        search.hard_deadline = available;
        ++bursts;
        size_t misses = 0;
        try {
            while (now() < burst_end && misses < 256) {
                const size_t count = frontier.shallow + frontier.followups;
                // Reserve the beginning of the first burst for breadth. If it saturates, try depth.
                bool depth = bursts > 1 || now() >= begin + .020 || misses >= 128;
                frontier.expand(depth);
                misses = frontier.shallow + frontier.followups == count ? misses + 1 : 0;
                if (frontier.attempts % 64 == 0 && search.memory_pressure()) break;
            }
        } catch (const Deadline&) {}
        expansion_seconds += now() - begin;
        if (frontier.shallow + frontier.followups == original) { stop = "no-expansion"; break; }

        begin = now();
        try { integrate(std::min(end, begin + .060)); }
        catch (const Deadline&) { stop = "deadline"; solver_seconds += now() - begin; break; }
        solver_seconds += now() - begin;
        if (updates == before_updates) break;
        ++compared;
        if (policy_moved(prior, info->rm.strategy)) { ++moving; quiet = 0; }
        else ++quiet;
        if (quiet == 2) { stop = "stable"; break; }
    }
    double before_final = now();
    try { integrate(end); } catch (const Deadline&) {}
    solver_seconds += now() - before_final;
    Metrics m;
    m.text("native", native); m.text("selected", selected); m.text("stop", stop);
    m.set("rootPaths", frontier.roots.size()); m.set("replyMenus", frontier.shallow);
    m.set("followupMenus", frontier.followups); m.set("integratedFollowups", depth_integrated);
    m.set("completedUpdates", updates); m.set("bursts", bursts); m.set("compared", compared);
    m.set("moving", moving); m.set("stableStreak", quiet); m.set("expansionSeconds", expansion_seconds);
    m.set("solverSeconds", solver_seconds); m.set("elapsed", now() - start);
    return m;
}
}
