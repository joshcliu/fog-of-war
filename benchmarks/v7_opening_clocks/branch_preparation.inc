    // Work is performed only after both normal expansion workers have joined.
    struct PreparedRoot {
        std::weak_ptr<Node> node;
        double seconds;
    };
    std::vector<PreparedRoot> prepared_roots;
    std::unordered_map<Hist, size_t> already_expanded;
    std::string prepared_move;
    size_t prepared_seq = 0, matched_seq = 0;
    bool prepare_enabled = false;
    size_t matched_prepared = 0, matched_existing = 0;
    double matched_seconds = 0.;

    void measure_prepared(const std::vector<Root>& next, Hist history) {
        matched_prepared = matched_existing = 0;
        matched_seconds = 0.;
        matched_seq = prepared_seq;
        prepared_seq = 0;
        if (prepared_move.empty()) return;
        auto prior = already_expanded.find(history);
        if (prior != already_expanded.end()) matched_existing = prior->second;
        std::unordered_set<const Node*> actual_nodes;
        for (const auto& r : next)
            if (r.node->histories[me] == history) actual_nodes.insert(r.node.get());
        for (const auto& receipt : prepared_roots) {
            auto node = receipt.node.lock();
            if (node && actual_nodes.count(node.get())) {
                ++matched_prepared;
                matched_seconds += receipt.seconds;
            }
        }
        prepared_move.clear();
        prepared_roots.clear();
        already_expanded.clear();
    }

    void prepare_branches(Hist history, const Move& move, Metrics& metrics, double deadline) {
        const double started = now();
        const auto end = std::min(deadline - .20, started + .60);
        const auto old_deadline = hard_deadline;
        struct Restore { double& slot; double old; ~Restore() {slot = old;} } restore{hard_deadline, old_deadline};
        hard_deadline = end;
        const auto action = std::find_if(actual->actions.begin(), actual->actions.end(),
                                         [&](const Move& a){return uci(a) == uci(move);});
        if (action == actual->actions.end()) throw std::runtime_error("missing chosen private move");
        const size_t index = action - actual->actions.begin();
        prepared_move = uci(move);
        already_expanded.clear();
        prepared_roots.clear();
        std::vector<NodePtr> parents;
        std::unordered_set<const Node*> seen;
        std::map<Hist, std::vector<NodePtr>> pending;
        size_t before = 0, parent_expansions = 0;
        bool cutoff = false;
        auto collect = [&](const NodePtr& parent) {
            for (const auto& child : parent->children) {
                if (child->terminal || !seen.insert(child.get()).second) continue;
                const auto id = child->histories[me];
                if (child->children.empty()) pending[id].push_back(child);
                else { ++already_expanded[id]; ++before; }
            }
        };
        try {
            for (const auto& r : roots) {
                check_time(end);
                if (r.node->histories[me] != history) continue;
                auto opponent = r.node->children.at(index);
                if (opponent->terminal || !seen.insert(opponent.get()).second) continue;
                parents.push_back(opponent);
                if (!opponent->children.empty()) collect(opponent);
                if (parents.size() == 64) break;
            }
            for (const auto& p : parents) {
                if (p->children.empty() && expand(p, *evaluators.front())) {
                    ++parent_expansions;
                    collect(p);
                }
            }
            bool had_work = true;
            while (had_work) {
                had_work = false;
                for (auto& entry : pending) {
                    auto& nodes = entry.second;
                    if (nodes.empty()) continue;
                    check_time(end);
                    had_work = true;
                    auto node = nodes.back();
                    nodes.pop_back();
                    const auto t = now();
                    if (expand(node, *evaluators.front()))
                        prepared_roots.push_back({node, now() - t});
                }
            }
        } catch (const Deadline&) {
            cutoff = true;
        }
        metrics.text("preparedAction", prepared_move);
        metrics.set("preparedParents", parents.size());
        metrics.set("preparedOppExpanded", parent_expansions);
        metrics.set("preparedExisting", before);
        metrics.set("preparedNew", prepared_roots.size());
        metrics.set("preparedSeconds", now() - started);
        metrics.flag("preparedCutoff", cutoff);
    }
