// Experimental helper role. Supervisor deadlines use CLOCK_MONOTONIC on the wire.
#pragma once
#include <deque>

inline int run_queued_helper(bool side, uint64_t seed, const std::string& engine) {
    using namespace preview;
    Shadow helper(side, seed, engine);
    std::deque<Packet> pending;
    std::cout << "READY" << std::endl;
    std::string line;
    for (size_t seq = 1; std::getline(std::cin, line); ++seq) {
        Packet p{};
        std::istringstream header(line);
        size_t count;
        std::string forced;
        double wire_cutoff;
        if (!(header >> p.turn >> p.previous >> forced >> p.bank >> wire_cutoff >> count)
            || p.turn != seq || forced != "-" || !std::isfinite(wire_cutoff)
            || count != (seq == 1 && side ? 1u : 2u) || (p.previous == "-") != (seq == 1))
            throw std::runtime_error("Invalid queued helper request");
        for (size_t i = 0; i < count; ++i) {
            std::string view;
            if (!std::getline(std::cin, view) || view.size() != 64)
                throw std::runtime_error("Missing queued private view");
            p.views.push_back(view);
        }
        pending.push_back(std::move(p));
        timespec tick{};
        if (clock_gettime(CLOCK_MONOTONIC, &tick)) throw std::runtime_error("clock_gettime");
        double stop = now() + (wire_cutoff - (double(tick.tv_sec) + tick.tv_nsec * 1e-9)) - .05;
        size_t applied = 0;
        Answer answer;
        while (!pending.empty() && now() < stop) {
            const auto& packet = pending.front();
            if (packet.turn == 1) {
                Pool anchor(side, 4000000);
                for (const auto& view : packet.views) {
                    observe_pool(anchor, view);
                    helper.remember("o:" + view);
                }
                helper.anchor(anchor);
            } else {
                bool current = packet.turn == seq;
                auto result = helper.play(packet, now(), stop, current);
                if (current && now() < stop) answer = std::move(result);
            }
            pending.pop_front();
            ++applied;
        }
        answer.metrics.set("seq", seq);
        answer.metrics.set("pending", pending.size());
        answer.metrics.set("applied", applied);
        answer.metrics.set("searchedRoots", answer.roots.size());
        answer.metrics.text("choice", answer.move);
        answer.metrics.fields["consumed"] = consumed_events(helper.read_recall(), helper.tip());
        std::cout << answer.metrics.json() << std::endl;
    }
    return 0;
}

