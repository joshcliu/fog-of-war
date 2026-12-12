    bool use_information_seed = false;
    size_t seed_updates = 0, seed_roots = 0;
    int first_choice = -1, combined_choice = -1;
    void seed_private_root(Hist history) {
        seed_updates = actual->rm.updates;
        seed_roots = 0;
        first_choice = combined_choice = -1;
        if (seed_updates) return;
        const auto& policy = actual->rm.strategy;
        first_choice = int(std::max_element(policy.begin(),policy.end()) - policy.begin());
        InformationSeed tally(policy.size());
        for (const auto& g : groups) {
            for (size_t i = 0; i < g.roots.size(); ++i) {
                const auto& n = g.roots[i].node;
                const double weight = g.prior * g.chance[i];
                if (n->histories[me] != history || weight <= 0.) continue;
                if (n->info != actual || n->children.size() != policy.size()) return;
                Vec utilities;
                utilities.reserve(n->children.size());
                for (const auto& child : n->children) {
                    if (!child->children.empty()) return;
                    utilities.push_back(child->value);
                }
                ++seed_roots;
                tally.add(utilities, weight);
            }
        }
        combined_choice = tally.leader();
        if (combined_choice >= 0 && combined_choice != first_choice) {
            std::fill(actual->rm.strategy.begin(), actual->rm.strategy.end(), 0.);
            actual->rm.strategy.at(size_t(combined_choice)) = 1.;
        }
    }
