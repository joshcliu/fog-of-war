// Seed only a new, as-yet-untrained root policy from its shared information set.
struct InformationSeed {
    Vec totals;
    int reference = -1;
    bool disagreement = false;
    double mass = 0.;

    explicit InformationSeed(size_t actions) : totals(actions) {}

    void add(const Vec& values, double weight) {
        if (!(weight > 0.)) return;
        if (values.size() != totals.size() || values.empty())
            throw std::runtime_error("Invalid root action utilities");
        const int favorite = int(std::max_element(values.begin(), values.end()) - values.begin());
        if (reference < 0) reference = favorite;
        disagreement |= reference != favorite;
        mass += weight;
        for (size_t a = 0; a < totals.size(); ++a) totals[a] += weight * values[a];
    }

    int leader() const {
        if (!disagreement || mass <= 0.) return -1;
        const size_t best = size_t(std::max_element(totals.begin(), totals.end()) - totals.begin());
        for (size_t a = 0; a < totals.size(); ++a)
            if (a != best && totals[best] - totals[a] <= 1e-10 * mass) return -1;
        return int(best);
    }
};
