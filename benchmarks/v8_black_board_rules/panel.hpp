// Research-only observation of a completed, quiescent v7 search.
inline Metrics black_board_panel(const Agent& agent) {
    const auto& search = *agent.search;
    Metrics result;
    if (search.me || !search.actual || search.actual->identity != Identity{false, agent.history}) {
        result.text("status", "no current Black information set");
        return result;
    }
    const auto& menu = search.actual->actions;
    std::unordered_map<State, size_t, Hash> indices;
    std::vector<Vec> sums;
    Vec weights;
    size_t histories = 0;
    double end = now() + .20;
    try {
        for (const auto& g : search.groups) {
            for (size_t i = 0; i < g.roots.size(); ++i) {
                check_time(end);
                const auto& n = g.roots[i].node;
                double mass = g.reach * g.chance.at(i);
                if (n->histories[false] != agent.history || mass == 0.) continue;
                if (!std::isfinite(mass) || mass < 0.) throw std::runtime_error("invalid reach weight");
                if (n->terminal || n->children.size() != menu.size() || !n->info) {
                    result.text("status", "incomplete common menu");
                    return result;
                }
                if (n->info->rm.strategy != search.actual->rm.strategy) {
                    result.text("status", "inconsistent root strategy");
                    return result;
                }
                auto j = indices.emplace(n->board, weights.size());
                if (j.second) {
                    sums.emplace_back(menu.size(), 0.);
                    weights.push_back(0.);
                }
                size_t k = j.first->second;
                weights[k] += mass;
                ++histories;
                for (size_t a = 0; a < menu.size(); ++a) {
                    if (uci(n->info->actions.at(a)) != uci(menu[a])) throw std::runtime_error("inconsistent private menu");
                    sums[k][a] += mass * value(n->children.at(a), end);
                }
            }
        }
    } catch (const Deadline&) {
        result.text("status", "panel deadline");
        return result;
    }
    if (weights.empty()) {
        result.text("status", "zero represented mass");
        return result;
    }
    std::string values = "[", names = "[";
    for (size_t i = 0; i < sums.size(); ++i) {
        for (double& v : sums[i]) v /= weights[i];
        if (i) values += ",";
        values += array_json(sums[i]);
    }
    for (size_t i = 0; i < menu.size(); ++i) {
        if (i) names += ",";
        names += quote(uci(menu[i]));
    }
    result.text("status", "priced");
    result.fields["moves"] = names + "]";
    result.fields["values"] = values + "]";
    result.fields["weights"] = array_json(normalized(weights));
    result.fields["uncappedStrategy"] = array_json(search.actual->rm.strategy);
    result.set("nativeExpectedValue", search.previous_value);
    result.set("histories", histories);
    return result;
}
