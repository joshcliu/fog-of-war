// Predict next-update work among actions competitive across multiple solver passes.
// Every input is from the acting seat's current belief or its ordinary search.
bool cost_choice_enabled = false;

struct WorkObservation {
    std::string view;
    int replies;
};

static double work_estimate(const std::vector<WorkObservation>& sample) {
    std::map<std::string, int> totals;
    for (const auto& x : sample) totals[x.view] += x.replies;
    double work = 0.;
    for (const auto& x : sample) work += totals[x.view] - x.replies;
    return work / (sample.size() * (sample.size() - 1));
}

struct Forecast {
    std::array<double, 2> work{};
    std::array<int, 2> shown{};
    bool terminal = false;
};

bool estimate_move(const std::vector<const State*>& sample, Move move, double end, Forecast& f) const {
    for (int half = 0; half < 2; ++half) {
        std::vector<WorkObservation> seen;
        for (size_t i = 96*half; i < 96u*(half+1); ++i) {
            if (now() >= end) return false;
            const State child = ::apply(*sample[i], move);
            if (terminal(child).has_value()) { f.terminal = true; return true; }
            int count = 0;
            moves(child, !me, [&](Move) { ++count; });
            seen.push_back({observation(child, me), count});
            f.shown[half] += bool(visible(child, !me) & bit(move.to));
        }
        f.work[half] = work_estimate(seen);
    }
    return now() < end;
}

size_t choose_with_work(const Pool& belief, const std::vector<Vec>& passes, size_t ordinary,
                        double end, Metrics& metrics) {
    metrics.text("ordinaryMove", uci(actual->actions[ordinary]));
    if (passes.size() != 3 || now() >= end) return ordinary;
    const auto& values = actual->utilities;
    std::vector<size_t> alternatives;
    for (size_t a = 0; a < values.size(); ++a) {
        if (a == ordinary || values[a]+.04 < values[ordinary]) continue;
        int competitive = 0;
        for (const auto& v : passes) competitive += v[a]+.04 >= v[ordinary];
        if (competitive >= 2) alternatives.push_back(a);
    }
    std::sort(alternatives.begin(), alternatives.end(), [&](size_t a, size_t b) {
        if (values[a] == values[b]) return uci(actual->actions[a]) < uci(actual->actions[b]);
        return values[a] > values[b];
    });
    metrics.set("workAlternatives", alternatives.size());
    if (alternatives.empty()) return ordinary;
    RNG stream = rng;
    std::vector<const State*> sample;
    std::unordered_set<size_t> used;
    std::uniform_int_distribution<size_t> draw_board(0, belief.states.size()-1);
    while (sample.size() < 192) {
        const size_t i = draw_board(stream);
        if (used.insert(i).second) sample.push_back(&belief.states[i]);
    }
    Forecast reference;
    if (!estimate_move(sample, actual->actions[ordinary], end, reference)) {
        metrics.flag("workExpired", true); return ordinary;
    }
    if (reference.terminal || reference.work[0] <= 0. || reference.work[1] <= 0.) return ordinary;
    size_t best = ordinary;
    double best_gain = 0.;
    for (size_t i = 0; i < std::min(size_t(2), alternatives.size()); ++i) {
        const size_t a = alternatives[i];
        Forecast alt;
        if (!estimate_move(sample, actual->actions[a], end, alt)) {
            metrics.flag("workExpired", true); return ordinary;
        }
        if (alt.terminal || alt.shown[0] > reference.shown[0] || alt.shown[1] > reference.shown[1]) continue;
        const double gain = std::min(1.-alt.work[0]/reference.work[0], 1.-alt.work[1]/reference.work[1]);
        if (gain >= .25 && gain > best_gain) { best_gain = gain; best = a; }
    }
    if (now() >= end) { metrics.flag("workExpired", true); return ordinary; }
    metrics.set("workMinGain", best_gain);
    return best;
}
