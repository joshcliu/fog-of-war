    // Reproduce the order and private-history selection of harvest(). Rewards,
    // reach gifts and sampling still come from the ordinary constructor.
    void score_carried(CarryDraft& d, const std::atomic<bool>& filtered, double end) {
        std::vector<NodePtr> at_ply;
        std::unordered_set<Hist> opponent_histories;
        size_t visited=0;
        auto stopped=[&]{return filtered.load(std::memory_order_relaxed) || now()>=end;};
        std::function<void(const NodePtr&)> walk=[&](const NodePtr& n) {
            if ((++visited & 255)==0 && stopped()) throw Deadline("filter finished");
            const int p=ply(n->board);
            if (p==d.ply && !n->terminal) {
                at_ply.push_back(n);
                if (n->histories[me]==d.history) opponent_histories.insert(n->histories[!me]);
            } else if (p<d.ply) for (const auto& child:n->children) walk(child);
        };
        for (const auto& g:groups) for (const auto& r:g.roots) walk(r.node);
        std::unordered_set<Node*> seen;
        auto& evaluator=*evaluators.front();
        for (const auto& node:at_ply) {
            if (stopped() || d.scores.size()>=512) break;
            if (!opponent_histories.count(node->histories[!me]) || !node->children.empty()
                    || node->expanding || !seen.insert(node.get()).second) continue;
            auto moves=actions(node->board);
            std::vector<State> children;
            children.reserve(moves.size());
            for (auto m:moves) children.push_back(::apply(node->board,m));
            if (stopped()) break;
            if (!evaluator.provisional) evaluator.begin_prefix();
            auto values=evaluator.children(node->board,moves,children,end);
            d.scores.emplace_back(node.get(),std::move(values));
        }
    }
    CarryDraft* root_scores=nullptr;
    size_t consumed_scores=0, rejected_prefixes=0;
    void expand_roots() {
        auto& evaluator=*evaluators.front();
        auto* staged=root_scores;
        root_scores=nullptr;
        size_t matched=0;
        if (staged && !staged->scores.empty()) {
            std::unordered_set<Node*> seen;
            for (const auto& root:roots) {
                auto* n=root.node.get();
                if (n->terminal || !n->children.empty() || n->expanding || !seen.insert(n).second) continue;
                if (n!=staged->scores[matched].first) break;
                if (++matched==staged->scores.size()) break;
            }
            if (matched!=staged->scores.size()) {
                ++rejected_prefixes;
                evaluator.finish_prefix(false);
                staged=nullptr;
            }
        }
        size_t used=0;
        for (auto& root:roots) {
            const bool ready=staged && used<staged->scores.size() && staged->scores[used].first==root.node.get();
            if (expand(root.node,evaluator,ready ? &staged->scores[used].second : nullptr) && ready) {
                ++used; ++consumed_scores;
                if (used==staged->scores.size()) evaluator.finish_prefix(true);
            }
        }
        if (staged && used!=staged->scores.size()) throw std::logic_error("unconsumed Stockfish prefix");
    }

