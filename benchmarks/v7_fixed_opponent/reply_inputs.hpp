// Read-only diagnostic on the moving player's completed private tree.
namespace reply_inputs {
using namespace obscuro;

inline void describe(const Agent& bot, const std::array<std::string,2>& moves, std::ostream& out) {
    const auto roots = committed_defender::support(bot);
    std::map<Hist,std::pair<Hist,std::string>> parents;
    for (const auto& [edge,id] : bot.recall.links) parents.emplace(id,edge);
    std::set<Hist> used;
    double expected[2]{};
    out << "{\"roots\":" << roots.size() << ",\"rows\":[";
    bool first = true;
    for (const auto& [root,mass] : roots) {
        for (int arm=0; arm<2; ++arm) {
            const auto& node = root->children.at(committed_defender::index_of(*root->info,moves[arm]));
            const double native = value(node);
            expected[arm] += mass*native;
            if (node->children.empty()) continue;
            const Hist id = node->histories[!bot.side];
            if (!node->info || node->info->identity != Identity{!bot.side,id})
                throw std::logic_error("opposing reply identity differs");
            const auto& actions = node->info->actions;
            const auto& pi = node->info->rm.strategy;
            Vec utility;
            for (const auto& child : node->children) utility.push_back(value(child));
            if (actions.size()!=utility.size() || std::abs(dot(pi,utility)-native)>1e-8)
                throw std::logic_error("reply utilities differ from native backup");
            used.insert(id);
            out << (first?"":",") << "{\"arm\":" << arm << ",\"mass\":" << number(mass)
                << ",\"id\":" << id << ",\"fen\":" << quote(to_fen(node->board))
                << ",\"utility\":" << array_json(utility) << ",\"policy\":" << array_json(pi)
                << ",\"actions\":[";
            for (size_t j=0; j<actions.size(); ++j) out << (j?",":"") << quote(uci(actions[j]));
            out << "]}";
            first = false;
        }
    }
    out << "],\"native\":[" << number(expected[0]) << "," << number(expected[1]) << "],\"paths\":{";
    first = true;
    for (Hist id : used) {
        std::vector<std::string> events;
        for (Hist pos=id; pos; ) {
            const auto& edge = parents.at(pos);
            if (edge.first >= pos) throw std::logic_error("invalid recall ancestry");
            events.push_back(edge.second);
            pos=edge.first;
        }
        std::reverse(events.begin(),events.end());
        out << (first?"":",") << quote(std::to_string(id)) << ":[";
        for (size_t j=0;j<events.size();++j) out << (j?",":"") << quote(events[j]);
        out << "]";
        first=false;
    }
    out << "}}" << std::endl;
}
}
