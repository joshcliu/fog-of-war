// Read a policy already present in the previous completed private search.
inline Metrics prepared_reply(const Search& tree, Hist previous_history,
                              const std::string& committed, const std::vector<std::string>& views) {
    Metrics result;
    if (committed == "-" || views.size() != 2) return result;
    Hist id = previous_history;
    auto follow = [&](const std::string& event) {
        auto it = tree.recall.links.find({id, event});
        if (it == tree.recall.links.end()) return false;
        id = it->second;
        return true;
    };
    if (!follow("a:" + committed)) return result;
    for (const auto& view : views) {
        if (!follow("o:" + view)) return result;
    }
    auto found = tree.infos.find({tree.me, id});
    if (found == tree.infos.end()) return result;
    const auto& info = *found->second;
    const auto& distribution = info.rm.strategy;
    if (distribution.empty()) return result;
    auto top = std::max_element(distribution.begin(), distribution.end());
    result.text("priorChoice", uci(info.actions.at(top - distribution.begin())));
    result.set("priorMass", *top);
    result.flag("priorUnique", std::count(distribution.begin(), distribution.end(), *top) == 1);
    result.set("priorUpdates", info.rm.updates);
    result.set("priorVisits", info.visits);
    return result;
}
