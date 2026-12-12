// The previous tree owns these pointers until the future joins. A rejected draft
// has no write path into the solver, its evaluator, its recall table or its RNG.
struct HarvestWrites {
    struct Values { Vec utility; double mass; };
    std::unordered_map<Info*, Values> changed;
    std::vector<Node*> fresh;
    double baseline(Info& info, bool me, bool clear_opponent) const {
        const auto it = changed.find(&info);
        if (it != changed.end()) return dot(info.rm.strategy, it->second.utility);
        if (clear_opponent && info.player != me) return 0.;
        return dot(info.rm.strategy, info.cf_values);
    }
    void commit(const std::map<Identity,std::shared_ptr<Info>>& infos, bool me, bool clear_opponent) {
        if (clear_opponent) for (const auto& entry : infos) {
            auto& info = *entry.second;
            if (info.player != me) std::fill(info.cf_values.begin(), info.cf_values.end(), 0.);
        }
        for (auto node : fresh) node->fresh = false;
        for (auto& [info, values] : changed) {
            info->cf_values = std::move(values.utility);
            for (size_t i=0; i<info->cf_values.size(); ++i)
                info->utilities[i] = values.mass ? info->cf_values[i]/values.mass : 0.;
        }
    }
};
struct CarryDraft {
    uint64_t generation=0;
    Hist history=0;
    int ply=-1;
    bool covered=false;
    double began=0., ended=0.;
    HarvestWrites writes;
    std::vector<Root> roots;
    std::map<Identity,std::shared_ptr<Info>> registered;
    std::vector<Hist> active;
    std::vector<Group> groups;
    bool matches(uint64_t current_generation, Hist current_history, int current_ply) const {
        return generation==current_generation && history==current_history && ply==current_ply;
    }
};
