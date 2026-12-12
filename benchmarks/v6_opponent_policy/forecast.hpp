// Included inside obscuro after Recall. Each tag represents the simulated opponent's private past.
struct OpponentForecasts {
    using Counts = std::map<std::string, int>;
    std::map<Hist, Counts> by_history;
    size_t bindings = 0;

    void load(Recall& recall, bool me, const char* table) {
        State start = from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        std::map<std::string, State> first;
        for (auto move : actions(start)) first.emplace(uci(move), ::apply(start, move));
        std::istringstream stream(table);
        std::string line;
        while (std::getline(stream, line)) {
            if (line.empty()) continue;
            std::istringstream row(line);
            std::string side;
            size_t count;
            if (!(row >> side >> count) || count < 1 || count > 24)
                throw std::runtime_error("malformed policy transcript");
            std::vector<std::string> events(count);
            for (auto& event : events) row >> event;
            bool opponent = !me;
            if (side != (opponent ? "white" : "black")) continue;
            if (events[0] != "o:" + observation(start, opponent))
                throw std::runtime_error("invalid opponent's initial observation");
            size_t used = 1;
            State anchor = start;
            if (opponent) {
                // A Black engine starts after White moved. Its hypothetical White player
                // remembers which legal first move reached this particular world.
                if (count < 3) continue;
                if (events[1].compare(0, 2, "a:") != 0) throw std::runtime_error("missing first move");
                anchor = first.at(events[1].substr(2));
                if (events[2] != "o:" + observation(anchor,true))
                    throw std::runtime_error("invalid first move sight");
                used = 3;
            }
            Hist key = recall.append(0, "fresh:1:" + to_fen(anchor));
            for (size_t i=used; i<count; ++i) key=recall.append(key, events[i]);
            Counts counts;
            std::string move;
            int n;
            while (row >> move >> n) {
                if (n < 0 || !counts.emplace(move,n).second) throw std::runtime_error("invalid move counts");
            }
            if (counts.empty() || !by_history.emplace(key,std::move(counts)).second)
                throw std::runtime_error("invalid forecast key");
        }
    }
    Vec distribution(Hist key, const std::vector<Move>& moves) {
        auto found = by_history.find(key);
        if (found == by_history.end()) return {};
        const auto& counts = found->second;
        if (counts.size() != moves.size()) throw std::runtime_error("opponent policy menu mismatch");
        Vec probabilities;
        for (auto action : moves) probabilities.push_back(counts.at(uci(action)));
        double total=std::accumulate(probabilities.begin(),probabilities.end(),0.);
        if (total<8.) throw std::runtime_error("opponent policy support");
        for (auto& p : probabilities) p /= total;
        ++bindings;
        return probabilities;
    }
};
