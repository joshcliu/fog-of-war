// Included only in a separate diagnostic build from the archived RC18 sources.
// The harness asks after the worker has emitted its decision. No referee data
// is passed here. Origin, piece and hidden status are joined to the replay later.
struct AuditCount {
    size_t count = 0, expanded = 0;
    double weight = 0.;
};

struct AuditPool {
    AuditCount all, any_hidden;
    std::map<std::string, AuditCount> defender;

    void add(const State& before, Move capture, double w, const std::string& view,
             const NodePtr& after_node = nullptr) {
        ++all.count;
        all.weight += w;
        const State after = apply(before, capture);
        if (!survived(after, before.turn)) return;
        bool hidden = false;
        std::set<std::string> counted;
        moves(after, after.turn, [&](Move reply) {
            if (reply.to != capture.to || !survived(apply(after, reply), after.turn)) return;
            const std::string name = std::string(1, symbols[after.kind(reply.from)]) + uci(reply).substr(0, 2);
            if (!counted.insert(name).second) return;
            hidden |= view.at(reply.from) == '?';
            auto& item = defender[name];
            ++item.count;
            item.weight += w;
            if (after_node && after_node->info) {
                for (size_t i = 0; i < after_node->children.size(); ++i) {
                    const Move action = after_node->info->actions.at(i);
                    if (action.from == reply.from && action.to == reply.to) {
                        ++item.expanded;
                        break;
                    }
                }
            }
        });
        if (hidden) { ++any_hidden.count; any_hidden.weight += w; }
    }

    void write() const {
        auto mass = [&](const AuditCount& c) { return all.weight > 0 ? c.weight / all.weight : 0.; };
        std::cout << "{\"n\":" << all.count << ",\"totalWeight\":" << all.weight
                  << ",\"anyHidden\":[" << any_hidden.count << ',' << mass(any_hidden) << "],\"defenders\":{";
        bool first = true;
        for (const auto& [name, item] : defender) {
            if (!first) std::cout << ',';
            first = false;
            std::cout << '"' << name << "\":[" << item.count << ',' << mass(item) << ',' << item.expanded << ']';
        }
        std::cout << "}}";
    }
};

void audit_capture(const Pool& pool, const Search& search, Hist history, bool has_search,
                   const std::string& view, const std::string& action) {
    AuditPool whole, roots;
    const Move capture = parse_move(action);
    for (size_t i = 0; i < pool.states.size(); ++i) {
        whole.add(pool.states[i], capture, pool.weights.empty() ? 1. : pool.weights.at(i), view);
    }
    if (has_search) for (const auto& group : search.groups) {
        for (size_t i = 0; i < group.roots.size(); ++i) {
            const auto& node = group.roots[i].node;
            if (node->histories[search.me] != history) continue;
            NodePtr child;
            if (node->info) for (size_t j = 0; j < node->children.size(); ++j) {
                if (uci(node->info->actions.at(j)) == action) { child = node->children[j]; break; }
            }
            roots.add(node->board, capture, group.prior * group.chance.at(i), view, child);
        }
    }
    std::cout << std::setprecision(12) << "{\"pool\":";
    whole.write();
    std::cout << ",\"roots\":";
    roots.write();
    std::cout << '}' << std::endl;
}
