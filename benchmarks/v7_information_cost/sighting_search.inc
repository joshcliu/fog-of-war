    bool sighting_on = false;
    struct SightingLine { NodePtr reply; Move capture; size_t root_action; };
    std::vector<SightingLine> sighting_lines;
    uint64_t sighting_bound = 0, sighting_replies = 0, sighting_answers = 0;
    double sighting_setup_end = 0.;
    bool sighting_fixed = false;

    void find_sightings() {
        const double limit = sighting_fixed ? hard_deadline : std::min(sighting_setup_end, now()+.006);
        std::vector<NodePtr> actual_roots;
        for (auto& group : groups) for (auto& root : group.roots) {
            if (now() >= limit) return;
            if (root.node->info == actual) actual_roots.push_back(root.node);
        }
        std::vector<size_t> ordered(actual->actions.size());
        std::iota(ordered.begin(), ordered.end(), 0);
        std::stable_sort(ordered.begin(), ordered.end(), [&](size_t a,size_t b) {
            return actual->utilities[a] > actual->utilities[b];
        });
        const size_t count = std::min<size_t>(64, actual_roots.size());
        // Uniformly spaced in the carried root list. This changes only where we look.
        for (size_t i=0; i<count; ++i) {
            const auto& root = actual_roots[(2*i+1)*actual_roots.size()/(2*count)];
            const auto before = observation(root->board,!me);
            for (size_t rank=0; rank<std::min<size_t>(6,ordered.size()); ++rank) {
                if (now() >= limit) return;
                const size_t a = ordered[rank];
                if (actual->utilities[a]+.10 < actual->utilities[ordered.front()]) break;
                const auto& reply = root->children[a];
                if (reply->terminal) continue;
                auto legal = actions(reply->board);
                auto indices = sighting_captures(before, observation(reply->board,!me), legal, !me);
                for (auto j : indices) sighting_lines.push_back({reply,legal[j],a});
            }
        }
    }
    NodePtr sighting_target(uint64_t attempt, int& kind) {
        if (attempt == 8) find_sightings();
        if (attempt < 8 || attempt%4) return {};
        for (auto& line : sighting_lines) {
            auto& reply = line.reply;
            if (reply->children.empty()) {
                if (!reply->expanding) {kind=1; return reply;}
                continue;
            }
            for (size_t j=0; j<reply->children.size(); ++j) {
                auto m = reply->info->actions[j];
                if (m.from != line.capture.from || m.to != line.capture.to || m.promotion != line.capture.promotion) continue;
                auto& answer = reply->children[j];
                if (answer->children.empty() && !answer->terminal && !answer->expanding) {kind=2; return answer;}
            }
        }
        return {};
    }
