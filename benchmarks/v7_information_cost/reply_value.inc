    // All fields are turn-local and all tree access occurs under the native search lock.
    int reply_mode = 0;
    struct ReplyRow {
        NodePtr node;
        double mass;
        bool own;
    };
    struct ReplyTarget {
        NodePtr common, informed;
        double reach, gain;
        bool own;
    };
    using ReplyKey = std::tuple<Hist, int, std::vector<int>>;
    std::vector<ReplyTarget> reply_targets;
    Vec reply_flat, reply_weighted;
    RNG reply_rng;
    bool reply_fixed = false;
    double reply_end = infinity, reply_setup = 0., reply_gain[2]{};
    uint64_t reply_seed = 0, reply_published[2]{}, reply_builds = 0, reply_timed_out = 0;
    uint64_t reply_groups[2]{}, reply_splits[2]{}, reply_offers = 0, reply_alternator = 0;
    std::string reply_example;

    void begin_reply_allocation(bool fixed, double end) {
        reply_targets.clear(); reply_flat.clear(); reply_weighted.clear();
        reply_rng.seed(reply_seed ^ (generation * 0x9e3779b97f4a7c15ULL));
        reply_fixed = fixed; reply_end = end; reply_setup = 0.;
        reply_builds = reply_timed_out = reply_offers = reply_alternator = 0;
        reply_example.clear();
        for (int role = 0; role < 2; role++) {
            reply_published[role] = reply_groups[role] = reply_splits[role] = 0;
            reply_gain[role] = 0.;
        }
    }

    static int reply_move_key(const Move& mv) {
        return (mv.from * 64 + mv.to) * 8 + mv.promotion + 1;
    }

    static void add_reply_row(std::map<ReplyKey,std::vector<ReplyRow>>& bins,
                              const NodePtr& node, Hist history, int our_move,
                              double mass, bool own) {
        if (mass <= 0 || node->children.empty()) return;
        std::vector<int> menu;
        for (const auto& move : node->info->actions) menu.push_back(reply_move_key(move));
        bins[{history,our_move,std::move(menu)}].push_back({node,mass,own});
    }

    void build_reply_targets(double deadline) {
        reply_builds++;
        reply_targets.clear(); reply_flat.clear(); reply_weighted.clear();
        const auto& policy = actual->rm.strategy;
        if (policy.size() < 2) return;
        size_t favorite = std::max_element(policy.begin(),policy.end()) - policy.begin();
        size_t alternative = favorite == 0 ? 1 : 0;
        for (size_t i = 0; i < policy.size(); i++)
            if (i != favorite && actual->utilities[i] > actual->utilities[alternative]) alternative = i;
        if (std::abs(actual->utilities[favorite]-actual->utilities[alternative]) > .12) return;
        std::vector<std::pair<NodePtr,double>> worlds;
        double mass = 0.;
        size_t visited = 0;
        for (const auto& g : groups) for (size_t i = 0; i < g.roots.size(); i++) {
            if ((++visited & 63) == 0) check_time(deadline);
            const auto& r = g.roots[i];
            const auto& n = r.node;
            double w = g.prior * g.chance[i];
            if (w <= 0 || r.fresh || n->histories[me] != actual->identity.second ||
                ply(n->board) - n->trail->depth > 1 || n->children.size() != policy.size()) continue;
            mass += w;
            worlds.emplace_back(n,mass);
        }
        if (worlds.empty()) return;
        std::map<ReplyKey,std::vector<ReplyRow>> bins;
        size_t nworlds = std::min<size_t>(32,worlds.size());
        size_t cursor = 0;
        for (size_t j = 0; j < nworlds; j++) {
            check_time(deadline);
            double q = (j+.5)*mass/nworlds;
            while (cursor+1 < worlds.size() && worlds[cursor].second < q) cursor++;
            const NodePtr& root = worlds[cursor].first;
            for (size_t a : {favorite,alternative}) {
                NodePtr response = root->children[a];
                if (response->children.empty()) continue;
                const double branch_mass = .5/nworlds;
                add_reply_row(bins,response,root->histories[!me],-1,branch_mass,false);
                const Vec& response_policy = response->info->rm.strategy;
                for (size_t k = 0; k < response_policy.size(); k++)
                    add_reply_row(bins,response->children[k],root->histories[me],
                                  reply_move_key(actual->actions[a]),branch_mass*response_policy[k],true);
            }
        }
        std::vector<ReplyTarget> targets;
        for (const auto& entry : bins) {
            check_time(deadline);
            const auto& rows = entry.second;
            const bool own = rows.front().own;
            size_t count = rows.front().node->children.size();
            Vec coarse(count);
            std::map<Hist,Vec> fine;
            std::map<Hist,double> fine_mass;
            for (const auto& r : rows) {
                if ((++visited & 15) == 0) check_time(deadline);
                Hist h = r.node->histories[r.node->board.turn];
                Vec& values = fine.try_emplace(h,count,0.).first->second;
                fine_mass[h] += r.mass;
                for (size_t i = 0; i < count; i++) {
                    double u = r.mass * r.node->children[i]->reply_initial_value * (own?1.:-1.);
                    coarse[i] += u;
                    values[i] += u;
                }
            }
            reply_groups[own]++;
            if (fine.size() < 2) continue;
            reply_splits[own]++;
            size_t shared = std::max_element(coarse.begin(),coarse.end()) - coarse.begin();
            double total_gain = 0.;
            for (const auto& v : fine)
                total_gain += *std::max_element(v.second.begin(),v.second.end())-v.second[shared];
            if (total_gain <= 1e-9) continue;
            reply_gain[own] += total_gain;
            for (const auto& r : rows) {
                const auto h = r.node->histories[r.node->board.turn];
                const Vec& scores = fine.at(h);
                size_t best = std::max_element(scores.begin(),scores.end()) - scores.begin();
                double gain = (scores[best]-scores[shared])/fine_mass[h];
                targets.push_back({r.node->children[shared],r.node->children[best],r.mass,gain,r.own});
                if (gain > 1e-6 && reply_example.empty())
                    reply_example = std::string(own?"own/":"opponent/")+uci(r.node->info->actions[shared])+"/"+uci(r.node->info->actions[best]);
            }
        }
        check_time(deadline);
        reply_targets = std::move(targets);
        if (reply_targets.empty()) return;
        for (const auto& t : reply_targets) {
            reply_flat.push_back(t.reach);
            reply_weighted.push_back(t.reach*t.gain);
        }
        reply_flat = normalized(std::move(reply_flat));
        reply_weighted = normalized(std::move(reply_weighted));
    }

    NodePtr value_target(uint64_t attempt, bool& own) {
        if (attempt == 16 || attempt == 48) {
            double begin = now();
            double until = reply_fixed ? hard_deadline : std::min(reply_end,begin+.008);
            try { build_reply_targets(until); }
            catch (const Deadline&) {
                reply_timed_out++;
                reply_targets.clear(); reply_flat.clear(); reply_weighted.clear();
            }
            reply_setup += now()-begin;
        }
        if (reply_targets.empty() || attempt%4 != 1) return {};
        const auto& pick = reply_targets[draw(reply_mode==2?reply_weighted:reply_flat,reply_rng)];
        auto node = reply_alternator++%2 ? pick.informed : pick.common;
        own = pick.own;
        for (int depth=0; depth<4 && !node->children.empty() && !node->fresh; depth++)
            node=node->children[draw(node->info->rm.strategy,reply_rng)];
        if (node->terminal || !node->children.empty() || node->expanding) return {};
        reply_offers++;
        return node;
    }
