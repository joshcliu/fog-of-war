// Research-only commands. The supervisor has not yet fed back the forked move.
namespace lab {
inline void private_roots(const Agent& agent) {
    // Read-only export from the live acting player's search. Off-path worlds
    // are excluded by the same private-history predicate used in solve().
    std::cout << "{\"roots\":[";
    bool first = true;
    for (const auto& group : agent.search->groups) {
        for (size_t i = 0; i < group.roots.size(); ++i) {
            const auto& node = group.roots[i].node;
            if (node->histories[agent.side] != agent.history) continue;
            if (!first) std::cout << ',';
            first = false;
            std::ostringstream weight;
            weight.precision(17);
            weight << group.reach * group.chance[i];
            std::cout << "[" << quote(to_fen(node->board)) << "," << weight.str() << "]";
        }
    }
    std::cout << "]}" << std::endl;
}

inline void alternative(const Agent& agent, Move native, Metrics& metrics) {
    if (!agent.search->actual) return;
    const auto& info = *agent.search->actual;
    if (info.actions.size() < 2 || info.utilities.size() != info.actions.size()) return;
    size_t best = info.actions.size(), chosen = best;
    for (size_t i = 0; i < info.actions.size(); ++i) {
        if (!std::isfinite(info.utilities[i])) return;
        if (uci(info.actions[i]) == uci(native)) chosen = i;
        else if (best == info.actions.size() || info.utilities[i] > info.utilities[best]) best = i;
    }
    if (chosen == info.actions.size() || best == info.actions.size()) return;
    metrics.text("pairAlternative", uci(info.actions[best]));
    metrics.set("pairNativeUtility", info.utilities[chosen]);
    metrics.set("pairOtherUtility", info.utilities[best]);
}

inline void future_stream(Agent* agent, Fallback& fallback, uint64_t seed) {
    // Split one independently assigned seat seed into future component streams.
    // No board, cursor position, retained tree, score or cached evaluation is reset.
    RNG streams(seed);
    fallback.rng.seed(streams());
    if (agent) {
        agent->rng.seed(streams()); // Search holds a reference to this generator.
        agent->sampling.seed(streams());
        agent->safety.seed(streams());
        agent->caution.seed(streams());
        agent->fallback.rng.seed(streams());
        agent->recovery.rng.seed(streams());
        agent->model.rng.seed(streams());
        agent->belief.overflow_seed = streams();
        if (agent->spare) agent->spare->cursor.rng.seed(streams());
    }
    auto probe = agent ? agent->rng : fallback.rng;
    std::cout << "{\"seed\":" << seed << ",\"next\":" << probe() << "}" << std::endl;
}
}
