// Inside Search. Selection and publication occur under the native search mutex.
    enum class TwinMode { Off, Observe, IgnoreVisibility, SameView };
    TwinMode twin_mode = TwinMode::Off;
    bool twin_audit = false, twin_locked = false;
    size_t twin_leader = 0, twin_alternative = 0;
    uint64_t twin_attempts = 0, twin_published = 0, twin_hidden = 0;

    void lock_twin_actions() {
        if (actual->actions.size() < 2) return;
        const auto& policy = actual->rm.strategy;
        const auto& utility = actual->utilities;
        twin_leader = size_t(std::max_element(policy.begin(), policy.end()) - policy.begin());
        twin_alternative = twin_leader == 0 ? 1 : 0;
        for (size_t i = 0; i < utility.size(); ++i) {
            if (i != twin_leader && utility[i] > utility[twin_alternative]) twin_alternative = i;
        }
        twin_locked = true;
    }

    // Both children start from one particular world and one private rival past.
    // Comparing interned histories includes the rival's new observation.
    bool select_twin(NodePtr& node, bool& hidden) {
        if (node->fresh || node->info != actual) return false;
        const auto& left = node->children[twin_leader];
        const auto& right = node->children[twin_alternative];
        if (left->terminal || right->terminal) return false;
        hidden = left->histories[!me] == right->histories[!me];
        if (twin_mode == TwinMode::SameView && !hidden) return false;
        if (left->children.empty() == right->children.empty()) return false;
        const size_t missing = left->children.empty() ? twin_leader : twin_alternative;
        NodePtr next = node->children[missing];
        if (next->expanding) return false;
        actual->visit(missing);
        node = std::move(next);
        return true;
    }

    void twin_metrics(Metrics& metrics) const {
        metrics.set("twinAttempts", twin_attempts);
        metrics.set("twinPublished", twin_published);
        metrics.set("twinHiddenPublished", twin_hidden);
        if (!twin_locked) return;
        metrics.text("twinLeader", uci(actual->actions[twin_leader]));
        metrics.text("twinAlternative", uci(actual->actions[twin_alternative]));
        if (!twin_audit) return;
        size_t eligible = 0, paired = 0;
        for (const auto& root : roots) {
            if (root.node->info != actual) continue;
            const auto& a = root.node->children[twin_leader];
            const auto& b = root.node->children[twin_alternative];
            if (a->terminal || b->terminal || a->histories[!me] != b->histories[!me]) continue;
            ++eligible;
            if (!a->children.empty() && !b->children.empty()) ++paired;
        }
        metrics.set("sameViewRoots", eligible);
        metrics.set("sameViewPairedRoots", paired);
    }
