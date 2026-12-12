    struct Witness {
        State board;
        std::string prefix;
        double mass;
    };
    using Memories = std::map<std::string, double>;
    std::vector<Witness> witnesses;
    std::unordered_map<State, Memories, Hash> successors;
    const bool rememberSight = std::getenv("FOGITOS_SIGHT_MEMORY") != nullptr;
    const bool deepenReply = std::getenv("FOGITOS_SIGHT_REPLY") != nullptr;
    const bool memoryAudit = std::getenv("FOGITOS_MEMORY_AUDIT") != nullptr;
    RNG memoryRandom{0};
    double memorySeconds = 0.;
    bool memoryTimedOut = false;

    // A carried tree already knows its suffix. Histories that disagree with that
    // suffix, even though their endpoint board matches, cannot extend this node.
    Memories alternatives(const State& board, const std::string& native) const {
        const std::string suffix = native.empty() ? "|o" + observation(board,!me)
                                                  : native.substr(native.find('|'));
        const int start = native.empty() ? ply(board) : std::stoi(native);
        Memories found;
        auto hit = successors.find(board);
        if (hit != successors.end()) {
            for (const auto& [prefix,mass] : hit->second) {
                if (std::stoi(prefix) >= start || prefix.size() < suffix.size()) continue;
                if (!prefix.compare(prefix.size()-suffix.size(),suffix.size(),suffix)) found[prefix] += mass;
            }
        }
        double sum = 0.;
        for (const auto& item : found) sum += item.second;
        for (auto& item : found) item.second /= sum;
        return found;
    }

    void advance_memory(const std::string& actual, const std::vector<std::string>& views, double deadline) {
        if (!rememberSight) return;
        const double start = now(), end = std::min(deadline,start+.04);
        memoryTimedOut = false;
        successors.clear();
        // The two diagrams are ours, immediately after our committed move and
        // after the unknown response. No opposing action is read from the wire.
        if (actual != "-" && views.size()==2) {
            for (const auto& w : witnesses) {
                if (now()>=end) { successors.clear(); memoryTimedOut=true; break; }
                const auto own = parse_move(actual);
                auto legal = actions(w.board);
                if (std::none_of(legal.begin(),legal.end(),[&](Move m){
                    return m.from==own.from && m.to==own.to && m.promotion==own.promotion;
                })) continue;
                const auto middle = ::apply(w.board,own);
                if (observation(middle,me)!=views.front() || terminal(middle)) continue;
                const auto defender = actions(middle);
                const std::string previous = w.prefix+"|o"+observation(middle,!me);
                for (auto reply : defender) {
                    const auto next = ::apply(middle,reply);
                    if (observation(next,me)!=views.back()) continue;
                    successors[next][previous+"|a"+uci(reply)+"|o"+observation(next,!me)]
                        += w.mass/defender.size();
                }
            }
        }
        witnesses.clear();
        memorySeconds=now()-start;
    }

    void save_memory(double deadline) {
        const double start=now(), end=std::min(deadline,start+.04);
        // Systematic sampling on the current private root distribution preserves
        // root mass in expectation. Never multiply one world's mass by its number of histories.
        std::vector<Witness> pool;
        for (const auto& g : groups) {
            for (size_t i=0;i<g.roots.size();++i) {
                const auto& n=g.roots[i].node;
                const double mass=g.reach*g.chance[i];
                if (n->info!=actual || mass<=0.) continue;
                const auto native=defender_prefix(n,end);
                auto choices=alternatives(n->board,native);
                if (choices.empty()) {
                    choices[native.empty() ? std::to_string(ply(n->board))+"|o"+observation(n->board,!me) : native]=1.;
                }
                for (const auto& [p,q] : choices) pool.push_back({n->board,p,mass*q});
                if (now()>=end) {
                    memoryTimedOut=true;
                    memorySeconds+=now()-start;
                    return;
                }
            }
        }
        if (pool.size()<=64) witnesses=std::move(pool);
        else {
            double total=0.;
            for (const auto& w : pool) total+=w.mass;
            const double step=total/64.;
            double slot=step*std::generate_canonical<double,53>(memoryRandom), sum=pool[0].mass;
            size_t idx=0, last=pool.size();
            for (int j=0;j<64;++j,slot+=step) {
                while (idx+1<pool.size() && slot>=sum) sum+=pool[++idx].mass;
                if (last!=idx) {
                    witnesses.push_back(pool[idx]);
                    witnesses.back().mass=0.;
                    last=idx;
                }
                witnesses.back().mass+=step;
            }
        }
        memorySeconds+=now()-start;
    }
