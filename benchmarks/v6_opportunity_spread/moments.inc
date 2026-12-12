// Within one own-player traversal, all observations here share the same root information set.
struct RootOpportunity {
    Info* target;
    Vec mean_gap, squared_deviations;
    double mass = 0., largest_penalty = 0.;
    bool leader_changed = false;

    explicit RootOpportunity(Info* info) : target(info) {}

    void add(const Vec& values, double weight) {
        if (weight <= 0.) return;
        if (mean_gap.empty()) {
            mean_gap.resize(values.size());
            squared_deviations.resize(values.size());
        }
        const double best = *std::max_element(values.begin(), values.end());
        mass += weight;
        for (size_t a = 0; a < values.size(); ++a) {
            const double gap = best - values[a];
            const double delta = gap - mean_gap[a];
            mean_gap[a] += delta * (weight / mass);
            squared_deviations[a] += weight * delta * (gap - mean_gap[a]);
        }
    }

    Vec adjusted(const Vec& counterfactual_values) {
        Vec result = counterfactual_values;
        if (mass <= 0.) return result;
        for (size_t a = 0; a < result.size(); ++a) {
            const double cost = .5 * std::max(0., squared_deviations[a]);
            result[a] -= cost;
            largest_penalty = std::max(largest_penalty, cost / mass);
        }
        auto leader = [](const Vec& x) { return std::max_element(x.begin(),x.end()) - x.begin(); };
        leader_changed = leader(result) != leader(counterfactual_values);
        return result;
    }
};
