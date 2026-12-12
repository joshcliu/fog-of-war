// Qualification only. Recover the actual interned history for a cross-process comparison.
#pragma once

inline std::string consumed_events(const obscuro::Recall& recall, obscuro::Hist tip) {
    using namespace obscuro;
    std::unordered_map<Hist, const std::pair<Hist, std::string>*> ancestors;
    for (const auto& [edge, id] : recall.links) ancestors.emplace(id, &edge);
    std::vector<std::string> events;
    while (tip) {
        const auto& edge = *ancestors.at(tip);
        events.push_back(edge.second);
        tip = edge.first;
    }
    std::reverse(events.begin(), events.end());
    std::string json = "[";
    for (const auto& event : events) {
        if (json.size() > 1) json += ",";
        json += quote(event);
    }
    return json + "]";
}

inline int run_handoff_helper(bool side, uint64_t seed, const std::string& engine) {
    using namespace preview;
    Shadow helper(side, seed, engine);
    Pool anchor(side, 4000000);
    std::cout << "READY" << std::endl;
    std::string line;
    for (size_t turn = 1; std::getline(std::cin, line); ++turn) {
        std::istringstream header(line);
        Packet packet{};
        size_t count;
        std::string forced;
        double stop;
        if (!(header >> packet.turn >> packet.previous >> forced >> packet.bank >> stop >> count)
            || packet.turn != turn || count > 2 || forced != "-") {
            throw std::runtime_error("invalid helper turn");
        }
        for (size_t i = 0; i < count; ++i) {
            std::string view;
            if (!std::getline(std::cin, view) || view.size() != 64)
                throw std::runtime_error("missing private view");
            packet.views.push_back(view);
        }
        Answer answer;
        if (turn == 1) {
            if (packet.previous != "-") throw std::runtime_error("unexpected move at anchor");
            for (const auto& view : packet.views) {
                observe_pool(anchor, view);
                helper.remember("o:" + view);
            }
            helper.anchor(anchor);
        } else {
            answer = helper.play(packet, now());
        }
        answer.metrics.set("seq", turn);
        answer.metrics.set("searchedRoots", answer.roots.size());
        answer.metrics.text("choice", answer.move);
        answer.metrics.fields["consumed"] = consumed_events(helper.read_recall(), helper.tip());
        std::cout << answer.metrics.json() << std::endl;
    }
    return 0;
}
