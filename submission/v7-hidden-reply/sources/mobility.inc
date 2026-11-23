// Compare alternative actions only inside the mover's current private information set.
// Each child already has both players' post-move observation histories interned.
size_t mobility_choice(size_t incumbent, const WeightedRoots& roots_here, const Vec& mass,
                       Metrics& report) const {
    const auto& moves_here = actual->actions;
    const size_t n = moves_here.size();
    if (n < 2 || roots_here.empty() || actual->rm.updates == 0) return incumbent;
    const double cutoff = std::min(hard_deadline, now() + .008);
    Vec obscurity(n), exposure(n), seen_mass(n);
    std::vector<bool> eligible(n, true);
    std::vector<std::unordered_map<Hist,double>> own_views(n);
    for (size_t i = 0; i < roots_here.size(); ++i) {
        if (now() >= cutoff) return incumbent; // partial panels never select a move
        const auto& root = *roots_here[i].first;
        if (root.info != actual || root.children.size() != n) return incumbent;
        std::unordered_map<Hist,size_t> indistinguishable;
        for (auto& c : root.children) ++indistinguishable[c->histories[!me]];
        for (size_t a = 0; a < n; ++a) {
            const auto& child = *root.children[a];
            // Keep captures, promotions, terminal continuations and checks with native search.
            if (child.terminal || moves_here[a].promotion >= 0 ||
                child.board.colors[!me] != root.board.colors[!me]) eligible[a] = false;
            const auto their_king = child.board.colors[!me] & child.board.pieces[5];
            if (!their_king || attacked(child.board,__builtin_ctzll(their_king),me)) eligible[a] = false;
            const auto king = child.board.colors[me] & child.board.pieces[5];
            if (!king || attacked(child.board,__builtin_ctzll(king),!me)) exposure[a] += mass[i];
            obscurity[a] += mass[i] * std::log2(double(indistinguishable.at(child.histories[!me])));
            own_views[a][child.histories[me]] += mass[i];
        }
    }
    if (!eligible[incumbent]) return incumbent;
    for (size_t a=0; a<n; ++a)
        for (const auto& [view,p] : own_views[a]) if (p>0.) seen_mass[a] -= p*std::log2(p);
    // Equal weight per bit of hidden branching and own observation information.
    const auto information = [&](size_t a) {return obscurity[a] + seen_mass[a];};
    size_t selected = incumbent;
    double best = 0.;
    for (size_t a=0; a<n; ++a) {
        const double loss = actual->utilities[incumbent] - actual->utilities[a];
        const double extra = information(a) - information(incumbent);
        if (!eligible[a] || exposure[a]>exposure[incumbent]+1e-12 || loss>.04 || extra<1.) continue;
        const double advantage = .02*extra - std::max(0.,loss);
        if (advantage > best) { best=advantage; selected=a; }
    }
    if (now() >= cutoff) return incumbent;
    report.flag("mobilityCompared",true);
    report.text("mobilityOriginal",uci(moves_here[incumbent]));
    report.set("opponentBitsDelta",obscurity[selected]-obscurity[incumbent]);
    report.set("ownBitsDelta",seen_mass[selected]-seen_mass[incumbent]);
    report.set("nativeUtilityCost",actual->utilities[incumbent]-actual->utilities[selected]);
    report.flag("mobilitySwitch",selected!=incumbent);
    return selected;
}
