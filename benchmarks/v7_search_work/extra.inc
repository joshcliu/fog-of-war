// Called only after the ordinary search and its expansion workers have finished.
struct ExtraWork {
    double budget = 0, elapsed = 0;
    size_t passes = 0, opponentNodes = 0, answerNodes = 0;
};

static std::vector<size_t> policy_order(const Info& info) {
    std::vector<size_t> order(info.actions.size());
    std::iota(order.begin(), order.end(), 0);
    std::stable_sort(order.begin(), order.end(), [&](size_t a, size_t b) {
        if (info.rm.strategy[a] != info.rm.strategy[b])
            return info.rm.strategy[a] > info.rm.strategy[b];
        return info.utilities[a] > info.utilities[b];
    });
    return order;
}

void deepen_replies(Hist history, double until, ExtraWork& work, RNG random) {
    // Random weighted order without replacement, over compatible roots only.
    std::vector<std::pair<double, NodePtr>> ordered;
    std::exponential_distribution<double> race(1.);
    for (const auto& g : groups) {
        for (size_t i = 0; i < g.roots.size(); ++i) {
            const auto& node = g.roots[i].node;
            double mass = g.reach * g.chance[i];
            if (mass > 0 && node->info == actual && node->histories[me] == history)
                ordered.emplace_back(race(random) / mass, node);
        }
    }
    std::stable_sort(ordered.begin(), ordered.end(),
                     [](const auto& a, const auto& b) { return a.first < b.first; });
    const auto moves = policy_order(*actual);
    auto& engine = *evaluators.front();
    // Explore the most likely response across worlds first, then the runner-up.
    // Each expanded node evaluates its complete legal menu. Opponent ordering
    // uses the acting player's shared information-set policy on this tree.
    for (size_t rank = 0; rank < 2; ++rank) {
        for (const auto& entry : ordered) {
            const auto& root = entry.second;
            for (size_t i = 0; i < std::min<size_t>(2, moves.size()); ++i) {
                if (now() >= until) return;
                const auto& opponent = root->children.at(moves[i]);
                if (opponent->terminal) continue;
                if (opponent->children.empty() && expand(opponent, engine))
                    ++work.opponentNodes;
                if (now() >= until) return;
                const auto replies = policy_order(*opponent->info);
                if (rank < replies.size() && expand(opponent->children.at(replies[rank]), engine))
                    ++work.answerNodes;
            }
        }
    }
}

template<class Record>
ExtraWork spend_extra(Hist history, const std::string& mode, int ms, Record record) {
    ExtraWork work;
    if (mode.empty() || actual->actions.size() < 2) return work;
    if ((mode != "refine" && mode != "reply") || ms <= 0)
        throw std::runtime_error("invalid extra search settings");
    const double start = now();
    work.budget = std::clamp((hard_deadline - start - 20.) / 20., 0., ms / 1000.);
    if (work.budget < .025) { work.budget = 0; return work; }
    const double end = start + work.budget;
    if (mode == "reply")
        deepen_replies(history, start + work.budget * 2. / 3., work, rng);
    // Finish each admitted solver pass. Leave the arena deadline in force.
    double lastPass = 0;
    while (now() + lastPass < end) {
        double before = now();
        iteration();
        ++work.passes;
        record();
        lastPass = now() - before;
    }
    work.elapsed = now() - start;
    return work;
}
