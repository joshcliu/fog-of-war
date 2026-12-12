// Included inside Search, after the definitions of State, Group, Info and WeightedRoots.
struct CurrentBoardMass {
    std::vector<std::pair<size_t,double>> slots;
    size_t distinct = 0;

    void prepare(const std::vector<Group>& groups, bool me, Hist history, double deadline) {
        slots.clear();
        std::unordered_map<State,size_t,Hash> multiplicities;
        size_t idx=0;
        for (const auto& group:groups) for (const auto& root:group.roots) {
            if ((idx++ & 1023u)==0) check_time(deadline);
            if (root.node->histories[me]==history) ++multiplicities[root.node->board];
        }
        distinct=multiplicities.size();
        if (!distinct) throw std::runtime_error("no current boards");
        idx=0;
        for (const auto& group:groups) for (const auto& root:group.roots) {
            if ((idx & 1023u)==0) check_time(deadline);
            if (root.node->histories[me]==history)
                slots.emplace_back(idx,1./distinct/multiplicities.at(root.node->board));
            ++idx;
        }
    }

    void apply(WeightedRoots& weights) const {
        double total=0.;
        for (auto [i,fraction]:slots) total+=weights[i].second;
        if (total<=0.) return;
        for (auto [i,fraction]:slots)
            weights[i].second=.75*weights[i].second+.25*total*fraction;
    }
};
bool board_mass_enabled=false;
CurrentBoardMass board_mass;
